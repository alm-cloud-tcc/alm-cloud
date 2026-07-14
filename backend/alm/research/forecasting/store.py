"""Shared storage for the forecasting study (GCS in cloud, local files in dev).

When ``ALM_FORECAST_BUCKET`` is set the study artifacts live in a GCS bucket, so
the API (running in one Cloud Run instance) and the Cloud Run Job (running in
another) share state despite ephemeral per-instance disks. When it is empty the
same functions fall back to the local package directory, keeping local
development and the test suite working without any GCP dependency.

``google-cloud-storage`` is imported lazily so the package imports cleanly even
where the library is absent.
"""

from __future__ import annotations

import json
from pathlib import Path

from alm.config import get_settings
from alm.research.forecasting import data as data_mod

RESULTS_FILE = "results.json"
_SNAPSHOT_FILES = ("prices.parquet", "macro.parquet", "metadata.json")


def _get_bucket(name: str):
    """Return a GCS bucket handle, or None if the library is unavailable."""
    try:
        from google.cloud import storage  # lazy: only needed in cloud
    except Exception:  # pragma: no cover - library missing in local/dev
        return None
    client = storage.Client(project=get_settings().gcp_project or None)
    return client.bucket(name)


def read_results() -> dict | None:
    """Load results.json from GCS when configured, otherwise from local disk."""
    settings = get_settings()
    if settings.forecast_bucket:
        bucket = _get_bucket(settings.forecast_bucket)
        if bucket is not None:
            blob = bucket.blob(RESULTS_FILE)
            if blob.exists():
                return json.loads(blob.download_as_bytes())
            return None
    path = data_mod.DATA_DIR / RESULTS_FILE
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


def upload_artifacts(directory: Path | None = None) -> None:
    """Upload results.json and the snapshot to the bucket (no-op without one)."""
    settings = get_settings()
    if not settings.forecast_bucket:
        return
    bucket = _get_bucket(settings.forecast_bucket)
    if bucket is None:
        return
    directory = directory or data_mod.DATA_DIR
    for name in (RESULTS_FILE, *_SNAPSHOT_FILES):
        path = directory / name
        if path.exists():
            bucket.blob(name).upload_from_filename(str(path))


def download_snapshot(directory: Path | None = None) -> bool:
    """Fetch the frozen snapshot from the bucket into ``directory``.

    Returns True when a snapshot was retrieved, False otherwise (missing bucket,
    missing objects or library absent).
    """
    settings = get_settings()
    if not settings.forecast_bucket:
        return False
    bucket = _get_bucket(settings.forecast_bucket)
    if bucket is None:
        return False
    directory = directory or data_mod.DATA_DIR
    directory.mkdir(parents=True, exist_ok=True)
    fetched = False
    for name in _SNAPSHOT_FILES:
        blob = bucket.blob(name)
        if blob.exists():
            blob.download_to_filename(str(directory / name))
            fetched = True
    return fetched
