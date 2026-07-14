"""Helpers for resolving persisted ALM calculation inputs."""

from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy.orm import Session

from alm.api.schemas import DashboardQuery
from alm.application.mappers import (
    assumption_to_curve,
    cohort_to_schedule,
    portfolio_to_schedule,
)
from alm.domain.finance.balance import Balance
from alm.domain.finance.yield_curve import YieldCurve
from alm.infrastructure.db.models import AssumptionSet, LiabilityCohort, Portfolio
from alm.infrastructure.repositories import (
    AssumptionRepository,
    LiabilityRepository,
    PortfolioRepository,
)


def resolve_persisted_balance(
    db: Session, q: DashboardQuery
) -> tuple[Portfolio, LiabilityCohort, AssumptionSet, Balance, YieldCurve]:
    portfolio = PortfolioRepository(db).get(q.portfolio_id)
    if portfolio is None:
        raise HTTPException(status_code=404, detail="Portfolio not found")
    cohort = LiabilityRepository(db).get(q.liability_cohort_id)
    if cohort is None:
        raise HTTPException(status_code=404, detail="Liability cohort not found")
    assumption = AssumptionRepository(db).get(q.assumption_set_id)
    if assumption is None:
        raise HTTPException(status_code=404, detail="Assumption set not found")

    expected_inflation = float(assumption.inflation_rate or 0.0)
    balance = Balance(
        assets=portfolio_to_schedule(portfolio, expected_inflation=expected_inflation),
        liabilities=cohort_to_schedule(cohort, expected_inflation=expected_inflation),
    )
    curve = assumption_to_curve(assumption)
    return portfolio, cohort, assumption, balance, curve
