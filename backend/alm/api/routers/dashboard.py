"""Minimal dashboard and consolidated PDF report.

Both endpoints resolve a portfolio, a liability cohort and a versioned
assumption set, build the ALM balance and run the consolidated calculation. A
:class:`CalculationRun` is persisted as an immutable audit-trail record.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from alm import __version__
from alm.api.persisted import resolve_persisted_balance
from alm.api.deps import get_current_user, get_db
from alm.api.schemas import CalculationRunOut, DashboardQuery
from alm.application.services import DashboardService
from alm.infrastructure.db.models import CalculationRun, User
from alm.infrastructure.repositories import (
    CalculationRunRepository,
)

router = APIRouter(prefix="/dashboard", tags=["Dashboard e relatórios"])
dashboard_service = DashboardService()


@router.post("", response_model=CalculationRunOut)
def build_dashboard(
    q: DashboardQuery,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> CalculationRun:
    """Consolidated balance view; persists a calculation run."""
    portfolio, cohort, assumption, balance, curve = resolve_persisted_balance(db, q)
    result = dashboard_service.build(balance, curve)
    run = CalculationRun(
        kind="balance_dashboard",
        portfolio_id=portfolio.id,
        liability_cohort_id=cohort.id,
        assumption_set_id=assumption.id,
        assumption_version=assumption.version,
        inputs=q.model_dump(),
        results=result,
        created_by=user.email,
    )
    run = CalculationRunRepository(db).add(run)
    run.created_at = run.created_at.isoformat() if run.created_at else None
    return run


@router.get("/runs", response_model=list[CalculationRunOut])
def list_runs(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    runs = CalculationRunRepository(db).list()
    out = []
    for r in runs:
        out.append(
            CalculationRunOut(
                id=r.id,
                kind=r.kind,
                assumption_version=r.assumption_version,
                results=r.results,
                created_by=r.created_by,
                created_at=r.created_at.isoformat() if r.created_at else None,
            )
        )
    return out


@router.get("/audit-summary")
def audit_summary(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    runs = CalculationRunRepository(db).list()
    by_kind: dict[str, int] = {}
    for run in runs:
        by_kind[run.kind] = by_kind.get(run.kind, 0) + 1
    latest = runs[0] if runs else None
    return {
        "application": "alm",
        "version": __version__,
        "generated_by": user.email,
        "run_count": len(runs),
        "runs_by_kind": by_kind,
        "latest_run": {
            "id": latest.id,
            "kind": latest.kind,
            "created_at": latest.created_at.isoformat() if latest.created_at else None,
        }
        if latest
        else None,
    }
