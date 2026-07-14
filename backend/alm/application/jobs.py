"""Scheduled routines executed without user interaction.

The recomputation routine refreshes the interest-rate risk metrics of every
persisted portfolio against the most recent liability group and the most recent
assumption version, recording one immutable audit run per portfolio. It is
triggered on a fixed schedule in deployment and can also be invoked on demand
through the ``/jobs/recompute`` endpoint.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from alm.application.mappers import (
    assumption_to_curve,
    cohort_to_schedule,
    portfolio_to_schedule,
)
from alm.application.services import InterestRateService
from alm.domain.finance.balance import Balance
from alm.infrastructure.db.models import CalculationRun
from alm.infrastructure.repositories import (
    AssumptionRepository,
    CalculationRunRepository,
    LiabilityRepository,
    PortfolioRepository,
)


def recompute_balances(session: Session, created_by: str = "scheduler") -> dict[str, int]:
    """Recompute balance metrics for every portfolio, recording audit runs.

    Uses the most recent liability group and the highest assumption version as
    the common valuation basis. Returns a summary with the number of runs
    created. If any of the three catalogs is empty, nothing is computed.
    """
    portfolios = PortfolioRepository(session).list()
    cohorts = LiabilityRepository(session).list()
    assumptions = AssumptionRepository(session).list()
    if not portfolios or not cohorts or not assumptions:
        return {"runs_created": 0, "portfolios": len(portfolios)}

    cohort = cohorts[-1]
    assumption = max(assumptions, key=lambda a: (a.version, a.id))
    expected_inflation = float(assumption.inflation_rate or 0.0)
    curve = assumption_to_curve(assumption)
    liabilities = cohort_to_schedule(cohort, expected_inflation=expected_inflation)
    service = InterestRateService()
    runs = CalculationRunRepository(session)

    created = 0
    for portfolio in portfolios:
        balance = Balance(
            assets=portfolio_to_schedule(portfolio, expected_inflation=expected_inflation),
            liabilities=liabilities,
        )
        metrics = service.balance_metrics(balance, curve)
        runs.add(
            CalculationRun(
                kind="scheduled_recompute",
                portfolio_id=portfolio.id,
                liability_cohort_id=cohort.id,
                assumption_set_id=assumption.id,
                assumption_version=assumption.version,
                inputs={"trigger": "scheduled", "created_by": created_by},
                results=metrics.as_dict(),
                created_by=created_by,
            )
        )
        created += 1
    return {"runs_created": created, "portfolios": len(portfolios)}
