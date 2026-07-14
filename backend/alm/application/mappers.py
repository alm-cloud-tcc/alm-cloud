"""Map persistence entities to pure domain objects.

Keeping this translation in the application layer prevents ORM types from
leaking into the domain (Clean Architecture dependency rule).
"""

from __future__ import annotations

from datetime import date

from alm.domain.finance.cashflows import CashFlowSchedule
from alm.domain.finance.instruments import (
    FixedRateBond,
    InflationLinkedBond,
    ZeroCouponBond,
    benefit_stream,
    combine,
)
from alm.domain.finance.yield_curve import YieldCurve
from alm.infrastructure.db.models import AssumptionSet, Instrument, LiabilityCohort, Portfolio


def instrument_to_schedule(
    instrument: Instrument, expected_inflation: float = 0.0
) -> CashFlowSchedule:
    if instrument.instrument_type == "equity_spot":
        # Equities have no contractual cash flows; they are modelled as a spot
        # holding valued at market price (unit price * quantity) at t=0. This
        # contributes their market value to assets_pv with ~0 duration.
        market_value = float(instrument.face_value) * float(instrument.quantity)
        return CashFlowSchedule.from_pairs([(0.0, market_value)])
    if instrument.instrument_type == "zero_coupon_bond":
        return ZeroCouponBond(
            face_value=float(instrument.face_value),
            maturity=float(instrument.maturity_years),
            quantity=float(instrument.quantity),
        ).cash_flows()
    if instrument.instrument_type == "inflation_linked_bond":
        return InflationLinkedBond(
            face_value=float(instrument.face_value),
            real_coupon_rate=float(instrument.coupon_rate),
            maturity=float(instrument.maturity_years),
            expected_inflation=expected_inflation,
            frequency=int(instrument.frequency),
            quantity=float(instrument.quantity),
        ).cash_flows()
    return FixedRateBond(
        face_value=float(instrument.face_value),
        coupon_rate=float(instrument.coupon_rate),
        maturity=float(instrument.maturity_years),
        frequency=int(instrument.frequency),
        quantity=float(instrument.quantity),
    ).cash_flows()


def portfolio_to_schedule(portfolio: Portfolio, expected_inflation: float = 0.0) -> CashFlowSchedule:
    return combine([instrument_to_schedule(i, expected_inflation) for i in portfolio.instruments])


def normalize_cohort_horizon(start_year: float, end_year: float) -> tuple[float, float]:
    """Map calendar-year horizons to years-from-valuation when users enter 2026…2050.

    Cash-flow times are measured in years from the valuation date (1, 2, 3…). Entering
    calendar years would place flows at t≈2000+ and drive PV to ~0 in the analyses.
    """
    start = float(start_year)
    end = float(end_year)
    if start >= 1900 or end >= 1900:
        base = float(date.today().year)
        rel_start = start - base
        rel_end = end - base
        if rel_start < 1:
            rel_start = 1.0
        if rel_end < rel_start:
            rel_end = rel_start
        return rel_start, rel_end
    return start, end


def cohort_to_schedule(cohort: LiabilityCohort, expected_inflation: float = 0.0) -> CashFlowSchedule:
    start, end = normalize_cohort_horizon(cohort.start_year, cohort.end_year)
    return benefit_stream(
        annual_payment=float(cohort.annual_payment),
        start_year=start,
        end_year=end,
        growth=float(cohort.growth_rate or 0.0),
        inflation=expected_inflation,
    )


def assumption_to_curve(assumption: AssumptionSet) -> YieldCurve:
    points = {float(t): float(r) for t, r in assumption.curve.items()}
    return YieldCurve.from_points(points)
