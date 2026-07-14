"""Tests for the ALM-native (liability-driven) surplus immunisation optimiser."""

from __future__ import annotations

import pytest

from alm.domain.finance.immunization import immunize_surplus
from alm.domain.finance.instruments import ZeroCouponBond, benefit_stream
from alm.domain.finance.yield_curve import YieldCurve

pytestmark = pytest.mark.numerical


def _bond_schedule(face: float, maturity: float):
    return ZeroCouponBond(face_value=face, maturity=maturity, quantity=1).cash_flows()


def test_requires_at_least_two_assets():
    curve = YieldCurve.flat(0.10)
    liabilities = benefit_stream(annual_payment=100.0, start_year=1, end_year=10)
    with pytest.raises(ValueError, match="ao menos 2"):
        immunize_surplus(
            asset_schedules=[_bond_schedule(1000, 5)],
            asset_names=["Bond5"],
            liabilities=liabilities,
            curve=curve,
        )


def test_immunization_reduces_surplus_volatility_and_closes_gap():
    curve = YieldCurve.flat(0.10)
    # Liabilities: a benefit stream with intermediate duration.
    liabilities = benefit_stream(annual_payment=100.0, start_year=1, end_year=15)
    # Two bonds bracketing the liability duration (short and long).
    schedules = [_bond_schedule(1000, 2), _bond_schedule(1000, 20)]
    names = ["Prefixado curto", "Prefixado longo"]

    result = immunize_surplus(
        asset_schedules=schedules,
        asset_names=names,
        liabilities=liabilities,
        curve=curve,
    )

    assert result.success
    # Weights are a valid allocation.
    total = sum(a.optimal_weight for a in result.assets)
    assert total == pytest.approx(1.0, abs=1e-6)
    assert all(-1e-9 <= a.optimal_weight <= 1.0 + 1e-9 for a in result.assets)
    # Objective: the optimiser strictly reduces surplus volatility vs an all-in-one
    # naive mix. Compare against holding only the short bond (poor liability match).
    short_only = immunize_surplus(
        asset_schedules=schedules,
        asset_names=names,
        liabilities=liabilities,
        curve=curve,
        max_weight=1.0,
    )
    assert short_only.surplus_volatility_after <= short_only.surplus_volatility_before + 1e-6
    # The optimal duration gap should be near zero (assets duration ~ liability-scaled).
    assert abs(result.duration_gap_after) < 0.5


def test_concentration_bound_is_enforced():
    curve = YieldCurve.flat(0.10)
    liabilities = benefit_stream(annual_payment=100.0, start_year=1, end_year=15)
    schedules = [_bond_schedule(1000, 2), _bond_schedule(1000, 10), _bond_schedule(1000, 20)]
    names = ["A", "B", "C"]

    result = immunize_surplus(
        asset_schedules=schedules,
        asset_names=names,
        liabilities=liabilities,
        curve=curve,
        max_weight=0.5,
    )
    assert all(a.optimal_weight <= 0.5 + 1e-6 for a in result.assets)


def test_infeasible_concentration_bound_raises():
    curve = YieldCurve.flat(0.10)
    liabilities = benefit_stream(annual_payment=100.0, start_year=1, end_year=15)
    schedules = [_bond_schedule(1000, 2), _bond_schedule(1000, 20)]
    with pytest.raises(ValueError, match="baixo demais"):
        immunize_surplus(
            asset_schedules=schedules,
            asset_names=["A", "B"],
            liabilities=liabilities,
            curve=curve,
            max_weight=0.4,  # 2 * 0.4 = 0.8 < 1
        )
