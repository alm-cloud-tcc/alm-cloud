"""Numerical reference tests for duration and convexity.

Reference values are computed independently in-test from the closed-form
definitions, then compared to the domain implementation. The effective
(curve-reprice) measures are checked against the analytical ones on a flat
curve as a consistency check.
"""

from __future__ import annotations

import numpy as np
import pytest

from alm.domain.finance.cashflows import CashFlowSchedule
from alm.domain.finance.duration import (
    convexity,
    effective_convexity,
    effective_duration,
    macaulay_duration,
    modified_duration,
    price_change_estimate,
)
from alm.domain.finance.pricing import present_value, present_value_flat
from alm.domain.finance.yield_curve import YieldCurve

pytestmark = pytest.mark.numerical

# 3-year annual 5% coupon bond at par (flat 5%).
SCHEDULE = CashFlowSchedule.from_pairs([(1, 50), (2, 50), (3, 1050)])
YIELD = 0.05


def _ref_macaulay(times, cfs, y):
    pv = sum(cf * (1 + y) ** -t for t, cf in zip(times, cfs))
    weighted = sum(t * cf * (1 + y) ** -t for t, cf in zip(times, cfs))
    return weighted / pv


def _ref_convexity(times, cfs, y):
    pv = sum(cf * (1 + y) ** -t for t, cf in zip(times, cfs))
    weighted = sum(t * (t + 1) * cf * (1 + y) ** -(t + 2) for t, cf in zip(times, cfs))
    return weighted / pv


def test_macaulay_duration_reference():
    expected = _ref_macaulay([1, 2, 3], [50, 50, 1050], YIELD)
    assert macaulay_duration(SCHEDULE, YIELD) == pytest.approx(expected, rel=1e-10)
    # Sanity: known value ~2.8594 years.
    assert macaulay_duration(SCHEDULE, YIELD) == pytest.approx(2.85941, rel=1e-4)


def test_modified_duration_reference():
    assert modified_duration(SCHEDULE, YIELD) == pytest.approx(
        macaulay_duration(SCHEDULE, YIELD) / (1 + YIELD), rel=1e-12
    )


def test_convexity_reference():
    expected = _ref_convexity([1, 2, 3], [50, 50, 1050], YIELD)
    assert convexity(SCHEDULE, YIELD) == pytest.approx(expected, rel=1e-10)


def test_effective_duration_matches_modified_on_flat_curve():
    curve = YieldCurve.flat(YIELD)
    eff = effective_duration(SCHEDULE, curve, bump=1e-5)
    mod = modified_duration(SCHEDULE, YIELD)
    # On a flat curve the effective duration converges to modified duration.
    assert eff == pytest.approx(mod, rel=1e-3)


def test_effective_convexity_matches_analytical_on_flat_curve():
    curve = YieldCurve.flat(YIELD)
    eff_c = effective_convexity(SCHEDULE, curve, bump=1e-4)
    assert eff_c == pytest.approx(convexity(SCHEDULE, YIELD), rel=1e-2)


def test_zero_coupon_duration_equals_maturity():
    zcb = CashFlowSchedule.from_pairs([(7, 1000)])
    assert macaulay_duration(zcb, 0.10) == pytest.approx(7.0, rel=1e-12)


def test_taylor_estimate_close_to_full_reprice():
    curve = YieldCurve.flat(YIELD)
    pv = present_value(SCHEDULE, curve)
    mod = modified_duration(SCHEDULE, YIELD)
    cvx = convexity(SCHEDULE, YIELD)
    dy = 0.01
    estimate = price_change_estimate(pv, mod, cvx, dy)
    actual = present_value_flat(SCHEDULE, YIELD + dy) - pv
    # Second-order Taylor must be within 0.1% of the full reprice for 100 bps.
    assert estimate == pytest.approx(actual, rel=1e-3)


def test_duration_decreases_with_yield():
    durations = [macaulay_duration(SCHEDULE, y) for y in (0.02, 0.05, 0.10, 0.15)]
    assert all(a >= b for a, b in zip(durations, durations[1:]))


def test_numpy_vectorisation_consistency():
    # Guard against accidental dtype issues in the schedule arrays.
    assert isinstance(SCHEDULE.times, np.ndarray)
    assert SCHEDULE.times.dtype == float
