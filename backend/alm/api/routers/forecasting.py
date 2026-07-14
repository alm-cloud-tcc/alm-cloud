"""Read-only access to the comparative forecasting study, plus regeneration.

The heavy machine-learning stack (torch, xgboost, shap) is never imported here.
Results are read from the shared store (GCS in cloud, local files in dev), and
regeneration runs as a dedicated Cloud Run Job when configured, or as an
in-process subprocess for local development.

Running the study out-of-process is deliberate: torch and xgboost cannot share
the API process (their OpenMP runtimes clash), and a Cloud Run Job survives
instance recycling and scale-to-zero, unlike an in-container subprocess.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status

from alm.api.deps import get_current_user, require_role
from alm.config import get_settings
from alm.infrastructure.db.models import User
from alm.research.forecasting import store

router = APIRouter(prefix="/forecasting", tags=["Modelos preditivos"])

# Local (dev) status/log live next to the snapshot; results come via `store`.
# backend/alm/api/routers/forecasting.py -> parents[2] == alm/
_DATA_DIR = Path(__file__).resolve().parents[2] / "research" / "forecasting" / "data"
_STATUS_FILE = _DATA_DIR / "status.json"
_LOG_FILE = _DATA_DIR / "regenerate.log"

# A local subprocess run older than this is treated as stale (never "infinite").
_MAX_LOCAL_RUN_SECONDS = 1800


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _read_json(path: Path) -> dict | None:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


def _pid_alive(pid) -> bool:
    try:
        os.kill(int(pid), 0)
    except (OSError, TypeError, ValueError):
        return False
    return True


def _age_seconds(iso: str | None) -> float | None:
    if not iso:
        return None
    try:
        started = datetime.fromisoformat(iso)
        return (datetime.now(tz=timezone.utc) - started).total_seconds()
    except ValueError:
        return None


def _job_name(settings) -> str:
    return (
        f"projects/{settings.gcp_project}"
        f"/locations/{settings.gcp_region}/jobs/{settings.forecast_job}"
    )


def _cloud_status(settings) -> dict:
    """Map the Cloud Run Job's latest execution to a study status."""
    try:
        from google.cloud import run_v2

        client = run_v2.ExecutionsClient()
        executions = list(client.list_executions(parent=_job_name(settings)))
    except Exception as exc:  # library missing or API error
        return {"state": "unknown", "detail": str(exc)}
    if not executions:
        return {"state": "idle"}
    latest = max(executions, key=lambda e: e.create_time)
    if (latest.running_count or 0) > 0:
        state = "running"
    elif (latest.succeeded_count or 0) > 0:
        state = "done"
    elif (latest.failed_count or 0) > 0:
        state = "failed"
    else:
        state = "running"  # just created / reconciling
    return {
        "state": state,
        "execution": latest.name.rsplit("/", 1)[-1],
        "updated_at": latest.create_time.isoformat() if latest.create_time else None,
    }


def _local_status() -> dict:
    data = _read_json(_STATUS_FILE)
    if not data:
        return {"state": "idle"}
    if data.get("state") == "running":
        age = _age_seconds(data.get("started_at"))
        too_old = age is not None and age > _MAX_LOCAL_RUN_SECONDS
        if too_old or not _pid_alive(data.get("pid")):
            data = {**data, "state": "stale"}
    return data


def _current_status(settings) -> dict:
    if settings.forecast_job:
        return _cloud_status(settings)
    return _local_status()


# --------------------------------------------------------------------------- #
# Endpoints
# --------------------------------------------------------------------------- #
@router.get("/results")
def get_results(_: User = Depends(get_current_user)) -> dict:
    """The full precomputed study (metrics, feature ranking, latest forecast)."""
    results = store.read_results()
    if results is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Estudo ainda não gerado. Use a regeneração para produzi-lo.",
        )
    return results


@router.get("/status")
def get_status(_: User = Depends(get_current_user)) -> dict:
    """Current regeneration state (idle | running | done | failed | stale)."""
    return _current_status(get_settings())


@router.post("/regenerate", status_code=status.HTTP_202_ACCEPTED)
def regenerate(user: User = Depends(require_role("admin"))) -> dict:
    """Trigger a fresh study run: a Cloud Run Job when configured, else local."""
    settings = get_settings()
    current = _current_status(settings)
    if current.get("state") == "running":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Uma geração já está em andamento.",
        )
    if settings.forecast_job:
        return _trigger_cloud_job(settings, user)
    return _trigger_local_subprocess(user)


def _trigger_cloud_job(settings, user: User) -> dict:
    try:
        from google.cloud import run_v2

        client = run_v2.JobsClient()
        operation = client.run_job(name=_job_name(settings))
        execution = operation.metadata.name.rsplit("/", 1)[-1] if operation.metadata else None
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Falha ao acionar o Cloud Run Job: {exc}",
        ) from exc
    return {
        "state": "running",
        "execution": execution,
        "trigger": user.email,
        "started_at": datetime.now(tz=timezone.utc).isoformat(),
    }


def _trigger_local_subprocess(user: User) -> dict:
    _DATA_DIR.mkdir(parents=True, exist_ok=True)
    log = _LOG_FILE.open("w", encoding="utf-8")
    proc = subprocess.Popen(
        [sys.executable, "-u", "-m", "alm.research.forecasting.experiment", "--refetch"],
        cwd=str(Path(__file__).resolve().parents[3]),
        stdout=log,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    started = {
        "state": "running",
        "pid": proc.pid,
        "trigger": user.email,
        "started_at": datetime.now(tz=timezone.utc).isoformat(),
        "updated_at": datetime.now(tz=timezone.utc).isoformat(),
    }
    _STATUS_FILE.write_text(json.dumps(started, ensure_ascii=False, indent=2), encoding="utf-8")
    return started
