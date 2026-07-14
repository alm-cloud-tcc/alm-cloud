"""Numerical reference tests for present value."""

from __future__ import annotations

import math

import pytest

from alm.domain.finance.cashflows import CashFlowSchedule
from alm.domain.finance.pricing import (
    internal_rate_of_return,
    present_value,
    present_value_flat,
)
from alm.domain.finance.yield_curve import YieldCurve

pytestmark = pytest.mark.numerical


def test_par_bond_prices_at_par():
    # 3-year annual 5% coupon bond discounted at flat 5% must price at par.
    schedule = CashFlowSchedule.from_pairs([(1, 50), (2, 50), (3, 1050)])
    pv = present_value_flat(schedule, 0.05)
    assert pv == pytest.approx(1000.0, rel=1e-10)


def test_present_value_flat_matches_manual():
    schedule = CashFlowSchedule.from_pairs([(1, 100), (2, 100), (3, 1100)])
    y = 0.08
    expected = 100 / 1.08 + 100 / 1.08**2 + 1100 / 1.08**3
    assert present_value_flat(schedule, y) == pytest.approx(expected, rel=1e-12)


def test_present_value_on_curve_uses_tenor_rates():
    schedule = CashFlowSchedule.from_pairs([(1, 1000), (2, 1000)])
    curve = YieldCurve.from_points({1: 0.10, 2: 0.12})
    expected = 1000 / (1.10**1) + 1000 / (1.12**2)
    assert present_value(schedule, curve) == pytest.approx(expected, rel=1e-12)


def test_flat_curve_equals_flat_rate():
    schedule = CashFlowSchedule.from_pairs([(1, 50), (2, 50), (3, 1050)])
    curve = YieldCurve.flat(0.05)
    assert present_value(schedule, curve) == pytest.approx(
        present_value_flat(schedule, 0.05), rel=1e-12
    )


def test_zero_present_value_for_empty_schedule():
    assert present_value_flat(CashFlowSchedule(), 0.05) == 0.0


def test_irr_recovers_yield():
    schedule = CashFlowSchedule.from_pairs([(1, 50), (2, 50), (3, 1050)])
    price = present_value_flat(schedule, 0.07)
    assert internal_rate_of_return(schedule, price) == pytest.approx(0.07, abs=1e-6)


def test_discount_factor_monotonic():
    curve = YieldCurve.flat(0.10)
    dfs = [curve.discount_factor(t) for t in (1, 2, 5, 10)]
    assert all(earlier > later for earlier, later in zip(dfs, dfs[1:]))
    assert math.isclose(curve.discount_factor(0), 1.0)
