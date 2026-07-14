"""Tests for balance metrics, sensitivity and scenarios (Epics E2 & E7)."""

from __future__ import annotations

import pytest

from alm.domain.finance.balance import Balance
from alm.domain.finance.cashflows import CashFlowSchedule
from alm.domain.finance.scenarios import (
    default_adverse_scenarios,
    evaluate_scenarios,
    selic_sensitivity,
)
from alm.domain.finance.sensitivity import (
    nonparallel_shift_table,
    parallel_shift_table,
)
from alm.domain.finance.yield_curve import YieldCurve

pytestmark = pytest.mark.numerical

ASSETS = CashFlowSchedule.from_pairs([(1, 200), (3, 200), (5, 1200)])
LIABILITIES = CashFlowSchedule.from_pairs([(2, 300), (4, 300), (6, 900)])
CURVE = YieldCurve.from_points({1: 0.10, 2: 0.105, 5: 0.11, 10: 0.115})
BALANCE = Balance(assets=ASSETS, liabilities=LIABILITIES)


def test_surplus_is_assets_minus_liabilities():
    m = BALANCE.metrics(CURVE)
    assert m.surplus == pytest.approx(m.assets_pv - m.liabilities_pv, rel=1e-12)


def test_funding_ratio_consistency():
    m = BALANCE.metrics(CURVE)
    assert m.funding_ratio == pytest.approx(m.assets_pv / m.liabilities_pv, rel=1e-12)


def test_parallel_shift_zero_row_equals_base():
    rows = parallel_shift_table(BALANCE, CURVE, [0])
    base_surplus = BALANCE.surplus_at(CURVE)
    assert rows[0].surplus == pytest.approx(base_surplus, rel=1e-12)
    assert rows[0].surplus_change == pytest.approx(0.0, abs=1e-9)


def test_parallel_shift_up_reduces_present_values():
    rows = parallel_shift_table(BALANCE, CURVE, [0, 100])
    assert rows[1].assets_pv < rows[0].assets_pv
    assert rows[1].liabilities_pv < rows[0].liabilities_pv


def test_sensitivity_matches_manual_reprice():
    rows = parallel_shift_table(BALANCE, CURVE, [100])
    shifted = CURVE.parallel_shift(0.01)
    from alm.domain.finance.pricing import present_value

    expected_assets = present_value(ASSETS, shifted)
    assert rows[0].assets_pv == pytest.approx(expected_assets, rel=1e-12)


def test_nonparallel_table_has_two_default_scenarios():
    rows = nonparallel_shift_table(BALANCE, CURVE)
    labels = {r.label.split(" ")[0] for r in rows}
    assert labels == {"steepener", "flattener"}


def test_nonparallel_rows_are_json_serializable():
    import json
    import math

    rows = nonparallel_shift_table(BALANCE, CURVE)
    payload = [r.as_dict() for r in rows]
    encoded = json.dumps(payload)
    decoded = json.loads(encoded)
    assert len(decoded) == 2
    for row in decoded:
        assert row["shift_bps"] is None
        assert row["short_shift_bps"] is not None
        assert row["long_shift_bps"] is not None
        assert not any(isinstance(v, float) and math.isnan(v) for v in row.values() if v is not None)


def test_adverse_scenarios_count_and_keys():
    results = evaluate_scenarios(BALANCE, CURVE)
    assert len(results) == 3
    keys = {r.key for r in results}
    assert keys == {"alta_juros", "steepener", "choque_inflacao"}


def test_rate_hike_scenario_changes_surplus():
    base = BALANCE.surplus_at(CURVE)
    results = evaluate_scenarios(BALANCE, CURVE)
    hike = next(r for r in results if r.key == "alta_juros")
    assert hike.surplus_change == pytest.approx(hike.surplus - base, rel=1e-9)


def test_selic_sensitivity_has_zero_baseline():
    rows = selic_sensitivity(BALANCE, CURVE, [0])
    assert rows[0].surplus_change == pytest.approx(0.0, abs=1e-9)


def test_selic_sensitivity_monotonic_surplus_in_rates():
    rows = selic_sensitivity(BALANCE, CURVE, [-100, 0, 100])
    # Liability-heavy long end: higher rates change surplus monotonically.
    surpluses = [r.surplus for r in rows]
    assert surpluses == sorted(surpluses) or surpluses == sorted(surpluses, reverse=True)


def test_default_scenarios_are_deterministic():
    a = [s.key for s in default_adverse_scenarios()]
    b = [s.key for s in default_adverse_scenarios()]
    assert a == b
