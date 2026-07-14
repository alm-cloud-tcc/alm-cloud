"""SELIC sensitivity and pre-defined adverse scenarios."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from alm.api.converters import to_balance
from alm.api.deps import get_current_user, get_db
from alm.api.persisted import resolve_persisted_balance
from alm.api.schemas import DashboardQuery, ScenarioRequest, SelicRequest
from alm.application.services import ScenarioService
from alm.infrastructure.db.models import CalculationRun, User
from alm.infrastructure.repositories import CalculationRunRepository

router = APIRouter(prefix="/scenarios", tags=["Cenários e sensibilidade"])
service = ScenarioService()


@router.post("/selic")
def selic(req: SelicRequest, _=Depends(get_current_user)) -> list[dict]:
    """Impact of SELIC moves (parallel curve shifts) on the balance."""
    balance, curve = to_balance(req)
    return service.selic(balance, curve, deltas_bps=tuple(req.deltas_bps))


@router.post("/selic/persisted")
def persisted_selic(
    q: DashboardQuery,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[dict]:
    """SELIC sensitivity resolved from saved catalog entities."""
    portfolio, cohort, assumption, balance, curve = resolve_persisted_balance(db, q)
    rows = service.selic(balance, curve)
    CalculationRunRepository(db).add(
        CalculationRun(
            kind="scenario_selic",
            portfolio_id=portfolio.id,
            liability_cohort_id=cohort.id,
            assumption_set_id=assumption.id,
            assumption_version=assumption.version,
            inputs=q.model_dump(),
            results={"rows": rows},
            created_by=user.email,
        )
    )
    return rows


@router.post("/adverse")
def adverse(req: ScenarioRequest, _=Depends(get_current_user)) -> list[dict]:
    """Evaluate the three catalogued adverse scenarios."""
    balance, curve = to_balance(req)
    return service.adverse_scenarios(balance, curve)


@router.post("/adverse/persisted")
def persisted_adverse(
    q: DashboardQuery,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[dict]:
    """Adverse scenarios resolved from saved catalog entities."""
    portfolio, cohort, assumption, balance, curve = resolve_persisted_balance(db, q)
    rows = service.adverse_scenarios(balance, curve)
    CalculationRunRepository(db).add(
        CalculationRun(
            kind="scenario_adverse",
            portfolio_id=portfolio.id,
            liability_cohort_id=cohort.id,
            assumption_set_id=assumption.id,
            assumption_version=assumption.version,
            inputs=q.model_dump(),
            results={"rows": rows},
            created_by=user.email,
        )
    )
    return rows
