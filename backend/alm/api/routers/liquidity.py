"""Liquidity ladder endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from alm.api.converters import to_schedule
from alm.api.deps import get_current_user, get_db
from alm.api.persisted import resolve_persisted_balance
from alm.api.schemas import LiquidityPersistedQuery, LiquidityRequest
from alm.application.services import LiquidityService
from alm.domain.finance.balance import Balance
from alm.infrastructure.db.models import CalculationRun, User
from alm.infrastructure.repositories import CalculationRunRepository

router = APIRouter(prefix="/liquidity", tags=["Liquidez"])
service = LiquidityService()


@router.post("/ladder")
def ladder(req: LiquidityRequest, _=Depends(get_current_user)) -> dict:
    """Liquidity ladder for ad-hoc asset and liability cash flows."""
    balance = Balance(
        assets=to_schedule(req.assets),
        liabilities=to_schedule(req.liabilities),
    )
    return service.ladder(balance, horizon=req.horizon, bucket_width=req.bucket_width)


@router.post("/ladder/persisted")
def persisted_ladder(
    q: LiquidityPersistedQuery,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    """Liquidity ladder resolved from saved catalog entities."""
    portfolio, cohort, assumption, balance, _curve = resolve_persisted_balance(db, q)
    result = service.ladder(balance, horizon=q.horizon, bucket_width=q.bucket_width)
    CalculationRunRepository(db).add(
        CalculationRun(
            kind="liquidity_ladder",
            portfolio_id=portfolio.id,
            liability_cohort_id=cohort.id,
            assumption_set_id=assumption.id,
            assumption_version=assumption.version,
            inputs=q.model_dump(),
            results=result,
            created_by=user.email,
        )
    )
    return result
