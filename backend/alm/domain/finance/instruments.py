"""Fixed-income instruments and benefit projections that emit cash flows.

These builders translate human-meaningful descriptions (a bond's face value and
coupon, or a benefit payment stream) into the :class:`CashFlowSchedule` objects
consumed by the pricing/duration engine. Keeping the translation in the domain
keeps the cash-flow convention auditable and reproducible.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .cashflows import CashFlowSchedule


@dataclass(frozen=True)
class FixedRateBond:
    """A vanilla fixed-rate bond.

    Parameters
    ----------
    face_value:
        Redemption (par) amount paid at maturity.
    coupon_rate:
        Annual coupon rate (decimal).
    maturity:
        Maturity in years.
    frequency:
        Coupon payments per year (1 = annual, 2 = semi-annual).
    quantity:
        Number of units held.
    """

    face_value: float
    coupon_rate: float
    maturity: float
    frequency: int = 1
    quantity: float = 1.0

    def cash_flows(self) -> CashFlowSchedule:
        if self.frequency < 1:
            raise ValueError("frequency must be >= 1.")
        if self.maturity <= 0:
            raise ValueError("maturity must be positive.")
        n = int(round(self.maturity * self.frequency))
        coupon = self.face_value * self.coupon_rate / self.frequency
        pairs: list[tuple[float, float]] = []
        for i in range(1, n + 1):
            t = i / self.frequency
            amount = coupon
            if i == n:
                amount += self.face_value
            pairs.append((t, amount * self.quantity))
        return CashFlowSchedule.from_pairs(pairs)


@dataclass(frozen=True)
class ZeroCouponBond:
    face_value: float
    maturity: float
    quantity: float = 1.0

    def cash_flows(self) -> CashFlowSchedule:
        return CashFlowSchedule.from_pairs([(self.maturity, self.face_value * self.quantity)])


@dataclass(frozen=True)
class InflationLinkedBond:
    """Simplified NTN-B-like bond indexed by an expected inflation assumption."""

    face_value: float
    real_coupon_rate: float
    maturity: float
    expected_inflation: float
    frequency: int = 1
    quantity: float = 1.0

    def cash_flows(self) -> CashFlowSchedule:
        if self.frequency < 1:
            raise ValueError("frequency must be >= 1.")
        if self.maturity <= 0:
            raise ValueError("maturity must be positive.")
        n = int(round(self.maturity * self.frequency))
        real_coupon = self.face_value * self.real_coupon_rate / self.frequency
        pairs: list[tuple[float, float]] = []
        for i in range(1, n + 1):
            t = i / self.frequency
            inflation_factor = (1.0 + self.expected_inflation) ** t
            amount = real_coupon * inflation_factor
            if i == n:
                amount += self.face_value * inflation_factor
            pairs.append((t, amount * self.quantity))
        return CashFlowSchedule.from_pairs(pairs)


def benefit_stream(
    annual_payment: float,
    start_year: float,
    end_year: float,
    growth: float = 0.0,
    inflation: float = 0.0,
) -> CashFlowSchedule:
    """A level/growing annual benefit stream (proxy for a liability cohort).

    Produces one flow per year in ``[start_year, end_year]`` growing at
    ``growth`` per year. ``inflation`` is added as an expected indexation
    component for nominal BD benefit projections. This is a deliberately simple
    liability model suitable for defined-benefit cohort projections.
    """
    if end_year < start_year:
        raise ValueError("end_year must be >= start_year.")
    pairs: list[tuple[float, float]] = []
    year = int(round(start_year))
    k = 0
    while year <= int(round(end_year)):
        nominal_growth = (1.0 + growth) * (1.0 + inflation) - 1.0
        amount = annual_payment * ((1.0 + nominal_growth) ** k)
        pairs.append((float(year), amount))
        year += 1
        k += 1
    return CashFlowSchedule.from_pairs(pairs)


def combine(schedules: list[CashFlowSchedule]) -> CashFlowSchedule:
    """Merge several schedules into one aggregated schedule."""
    pairs: list[tuple[float, float]] = []
    for s in schedules:
        for cf in s.flows:
            pairs.append((cf.time, cf.amount))
    if not pairs:
        return CashFlowSchedule()
    return CashFlowSchedule.from_pairs(pairs)


def sample_covariance(returns: np.ndarray) -> np.ndarray:
    """Sample covariance matrix from a (T x n) matrix of asset returns."""
    returns = np.asarray(returns, dtype=float)
    if returns.ndim != 2:
        raise ValueError("returns must be a 2D array (T observations x n assets).")
    return np.cov(returns, rowvar=False, ddof=1)
