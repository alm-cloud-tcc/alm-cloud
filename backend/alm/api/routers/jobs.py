"""Scheduled-routine endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from alm.api.deps import get_db, require_role
from alm.application.jobs import recompute_balances
from alm.infrastructure.db.models import User

router = APIRouter(prefix="/jobs", tags=["Rotinas agendadas"])


@router.post("/recompute")
def recompute(
    db: Session = Depends(get_db),
    user: User = Depends(require_role("admin")),
) -> dict:
    """Recompute balance metrics for every portfolio (scheduled routine).

    Records one immutable audit run per portfolio using the most recent
    liability group and assumption version. In deployment this endpoint is
    invoked on a fixed schedule; the same routine also runs in-process when the
    scheduler is enabled.
    """
    return recompute_balances(db, created_by=user.email)
