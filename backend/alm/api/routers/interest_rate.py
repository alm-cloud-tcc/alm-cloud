"""Interest-rate risk endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from alm.api.converters import to_balance, to_curve, to_schedule
from alm.api.deps import get_current_user, get_db
from alm.api.persisted import resolve_persisted_balance
from alm.api.schemas import (
    BalanceInput,
    BalanceMetricsResponse,
    DashboardQuery,
    DurationRequest,
    DurationResponse,
    PresentValueRequest,
    PresentValueResponse,
    SensitivityRequest,
    SensitivityRow,
)
from alm.application.services import InterestRateService
from alm.infrastructure.db.models import CalculationRun, User
from alm.infrastructure.repositories import CalculationRunRepository

router = APIRouter(prefix="/interest-rate", tags=["Risco de taxa de juros"])
service = InterestRateService()


@router.post("/present-value", response_model=PresentValueResponse)
def present_value(req: PresentValueRequest, _=Depends(get_current_user)) -> PresentValueResponse:
    """Present value of a cash-flow stream on a yield curve."""
    schedule = to_schedule(req.cash_flows)
    curve = to_curve(req.curve)
    return PresentValueResponse(present_value=service.present_value_on_curve(schedule, curve))


@router.post("/duration", response_model=DurationResponse)
def duration(req: DurationRequest, _=Depends(get_current_user)) -> DurationResponse:
    """Duration and convexity of a schedule (analytical + effective)."""
    schedule = to_schedule(req.cash_flows)
    curve = to_curve(req.curve)
    report = service.duration_report(schedule, curve)
    return DurationResponse(**report.as_dict())


@router.post("/balance-metrics", response_model=BalanceMetricsResponse)
def balance_metrics(req: BalanceInput, _=Depends(get_current_user)) -> BalanceMetricsResponse:
    """Net (asset vs liability) duration/convexity of the balance."""
    balance, curve = to_balance(req)
    metrics = service.balance_metrics(balance, curve)
    return BalanceMetricsResponse(**metrics.as_dict())


@router.post("/balance-metrics/persisted", response_model=BalanceMetricsResponse)
def persisted_balance_metrics(
    q: DashboardQuery,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> BalanceMetricsResponse:
    """Balance metrics resolved from saved catalog entities."""
    portfolio, cohort, assumption, balance, curve = resolve_persisted_balance(db, q)
    metrics = service.balance_metrics(balance, curve)
    CalculationRunRepository(db).add(
        CalculationRun(
            kind="interest_rate_balance_metrics",
            portfolio_id=portfolio.id,
            liability_cohort_id=cohort.id,
            assumption_set_id=assumption.id,
            assumption_version=assumption.version,
            inputs=q.model_dump(),
            results=metrics.as_dict(),
            created_by=user.email,
        )
    )
    return BalanceMetricsResponse(**metrics.as_dict())


@router.post("/sensitivity", response_model=list[SensitivityRow])
def sensitivity(req: SensitivityRequest, _=Depends(get_current_user)) -> list[SensitivityRow]:
    """Balance impact of parallel curve shifts (table + chart data)."""
    balance, curve = to_balance(req)
    rows = service.parallel_sensitivity(balance, curve, tuple(req.shifts_bps))
    return [SensitivityRow(**r) for r in rows]


@router.post("/sensitivity/persisted", response_model=list[SensitivityRow])
def persisted_sensitivity(
    q: DashboardQuery,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[SensitivityRow]:
    """Parallel sensitivity resolved from saved catalog entities."""
    portfolio, cohort, assumption, balance, curve = resolve_persisted_balance(db, q)
    rows = service.parallel_sensitivity(balance, curve)
    CalculationRunRepository(db).add(
        CalculationRun(
            kind="interest_rate_sensitivity",
            portfolio_id=portfolio.id,
            liability_cohort_id=cohort.id,
            assumption_set_id=assumption.id,
            assumption_version=assumption.version,
            inputs=q.model_dump(),
            results={"rows": rows},
            created_by=user.email,
        )
    )
    return [SensitivityRow(**r) for r in rows]


@router.post("/sensitivity/nonparallel", response_model=list[SensitivityRow])
def nonparallel(req: BalanceInput, _=Depends(get_current_user)) -> list[SensitivityRow]:
    """Balance impact of non-parallel (steepener/flattener) shifts."""
    balance, curve = to_balance(req)
    rows = service.nonparallel_sensitivity(balance, curve)
    return [SensitivityRow(**r) for r in rows]


@router.post("/sensitivity/nonparallel/persisted", response_model=list[SensitivityRow])
def persisted_nonparallel(
    q: DashboardQuery,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[SensitivityRow]:
    """Non-parallel sensitivity resolved from saved catalog entities."""
    portfolio, cohort, assumption, balance, curve = resolve_persisted_balance(db, q)
    rows = service.nonparallel_sensitivity(balance, curve)
    CalculationRunRepository(db).add(
        CalculationRun(
            kind="interest_rate_nonparallel_sensitivity",
            portfolio_id=portfolio.id,
            liability_cohort_id=cohort.id,
            assumption_set_id=assumption.id,
            assumption_version=assumption.version,
            inputs=q.model_dump(),
            results={"rows": rows},
            created_by=user.email,
        )
    )
    return [SensitivityRow(**r) for r in rows]
