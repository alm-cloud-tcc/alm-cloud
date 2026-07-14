"""ALM application services (use cases).

Each method is a thin orchestration over the pure domain functions. Inputs may
come directly from the API (ad-hoc cash flows/curves) or be resolved from
persisted entities via the mappers. Calculation runs are recorded in the audit trail.
"""

from __future__ import annotations

from dataclasses import dataclass

from alm.domain.finance.balance import Balance, BalanceMetrics
from alm.domain.finance.cashflows import CashFlowSchedule
from alm.domain.finance.duration import (
    convexity,
    effective_convexity,
    effective_duration,
    macaulay_duration,
    modified_duration,
)
from alm.domain.finance.immunization import ImmunizationResult, immunize_surplus
from alm.domain.finance.liquidity import liquidity_ladder, liquidity_summary
from alm.domain.finance.optimization import OptimizationResult, optimize_min_variance
from alm.domain.finance.pricing import present_value
from alm.domain.finance.projection import surplus_runoff_projection
from alm.domain.finance.scenarios import (
    Scenario,
    evaluate_scenarios,
    selic_sensitivity,
)
from alm.domain.finance.sensitivity import (
    nonparallel_shift_table,
    parallel_shift_table,
)
from alm.domain.finance.yield_curve import YieldCurve


@dataclass
class DurationReport:
    present_value: float
    macaulay_duration: float
    modified_duration: float
    convexity: float
    effective_duration: float
    effective_convexity: float

    def as_dict(self) -> dict:
        return self.__dict__.copy()


class InterestRateService:
    """Interest-rate risk: PV, duration, convexity, sensitivity."""

    def __init__(self, bump: float = 0.0001) -> None:
        self.bump = bump

    def present_value_on_curve(self, schedule: CashFlowSchedule, curve: YieldCurve) -> float:
        return present_value(schedule, curve)

    def duration_report(self, schedule: CashFlowSchedule, curve: YieldCurve) -> DurationReport:
        """Full duration/convexity report for a single schedule.

        The analytical Macaulay/modified/convexity use the schedule's internal
        yield (the flat rate repricing the schedule to its curve PV), while the
        effective measures bump the actual curve.
        """
        pv = present_value(schedule, curve)
        flat_yield = self._flat_equivalent_yield(schedule, curve, pv)
        return DurationReport(
            present_value=pv,
            macaulay_duration=macaulay_duration(schedule, flat_yield),
            modified_duration=modified_duration(schedule, flat_yield),
            convexity=convexity(schedule, flat_yield),
            effective_duration=effective_duration(schedule, curve, self.bump),
            effective_convexity=effective_convexity(schedule, curve, self.bump),
        )

    def balance_metrics(self, balance: Balance, curve: YieldCurve) -> BalanceMetrics:
        return balance.metrics(curve, self.bump)

    def parallel_sensitivity(
        self, balance: Balance, curve: YieldCurve, shifts_bps=(-100, -50, 0, 50, 100)
    ):
        return [r.as_dict() for r in parallel_shift_table(balance, curve, shifts_bps)]

    def nonparallel_sensitivity(self, balance: Balance, curve: YieldCurve, scenarios=None):
        return [r.as_dict() for r in nonparallel_shift_table(balance, curve, scenarios)]

    @staticmethod
    def _flat_equivalent_yield(
        schedule: CashFlowSchedule, curve: YieldCurve, pv: float
    ) -> float:
        from alm.domain.finance.pricing import internal_rate_of_return

        if not schedule or pv == 0:
            return curve.rate_at(1.0)
        return internal_rate_of_return(schedule, pv)


class ScenarioService:
    """SELIC sensitivity and pre-defined adverse scenarios."""

    def selic(self, balance: Balance, curve: YieldCurve, deltas_bps=None):
        kwargs = {"deltas_bps": deltas_bps} if deltas_bps else {}
        return [r.as_dict() for r in selic_sensitivity(balance, curve, **kwargs)]

    def adverse_scenarios(
        self, balance: Balance, curve: YieldCurve, scenarios: list[Scenario] | None = None
    ):
        return [r.as_dict() for r in evaluate_scenarios(balance, curve, scenarios)]


class OptimizationService:
    """Markowitz mean-variance optimisation with constraints."""

    def optimize(
        self,
        cov,
        mu=None,
        target_return: float | None = None,
        lower_bounds=None,
        upper_bounds=None,
        long_only: bool = True,
    ) -> OptimizationResult:
        return optimize_min_variance(
            cov,
            mu=mu,
            target_return=target_return,
            lower_bounds=lower_bounds,
            upper_bounds=upper_bounds,
            long_only=long_only,
        )


class ImmunizationService:
    """Liability-driven (ALM-native) surplus immunisation."""

    def immunize(
        self,
        asset_schedules: list[CashFlowSchedule],
        asset_names: list[str],
        liabilities: CashFlowSchedule,
        curve: YieldCurve,
        asset_tickers: list[str | None] | None = None,
        max_weight: float = 1.0,
    ) -> ImmunizationResult:
        return immunize_surplus(
            asset_schedules=asset_schedules,
            asset_names=asset_names,
            liabilities=liabilities,
            curve=curve,
            asset_tickers=asset_tickers,
            max_weight=max_weight,
        )


class LiquidityService:
    """Liquidity ladder: asset inflows versus liability outflows per period."""

    def ladder(
        self, balance: Balance, horizon: float | None = None, bucket_width: float = 1.0
    ) -> dict:
        rows = liquidity_ladder(balance, horizon, bucket_width)
        return {
            "ladder": [r.as_dict() for r in rows],
            "summary": liquidity_summary(rows),
        }


class DashboardService:
    """Consolidates the balance view for the minimal dashboard."""

    def __init__(self) -> None:
        self.interest = InterestRateService()
        self.scenarios = ScenarioService()

    def build(self, balance: Balance, curve: YieldCurve) -> dict:
        metrics = self.interest.balance_metrics(balance, curve)
        sensitivity = self.interest.parallel_sensitivity(balance, curve)
        nonparallel = self.interest.nonparallel_sensitivity(balance, curve)
        adverse = self.scenarios.adverse_scenarios(balance, curve)
        selic = self.scenarios.selic(balance, curve)
        projection = [r.as_dict() for r in surplus_runoff_projection(balance, curve)]
        return {
            "metrics": metrics.as_dict(),
            "sensitivity": sensitivity,
            "nonparallel_sensitivity": nonparallel,
            "scenarios": adverse,
            "selic_sensitivity": selic,
            "projection": projection,
        }
