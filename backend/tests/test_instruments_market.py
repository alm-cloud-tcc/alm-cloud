"""Tests for instrument cash-flow builders and the market-data adapter."""

from __future__ import annotations

import numpy as np
import pytest

from alm.domain.finance.instruments import (
    FixedRateBond,
    InflationLinkedBond,
    ZeroCouponBond,
    benefit_stream,
    combine,
    sample_covariance,
)
from alm.domain.finance.pricing import present_value_flat
from alm.infrastructure.market_data import (
    B3EquityProvider,
    BacenSgsProvider,
    TesouroProvider,
    _classify_tesouro,
    _parse_br_number,
)

pytestmark = pytest.mark.numerical


def test_fixed_rate_bond_cashflows():
    bond = FixedRateBond(face_value=1000, coupon_rate=0.05, maturity=3, frequency=1)
    sched = bond.cash_flows()
    assert len(sched) == 3
    assert sched.flows[-1].amount == pytest.approx(1050.0)
    assert present_value_flat(sched, 0.05) == pytest.approx(1000.0, rel=1e-10)


def test_semiannual_bond_has_double_flows():
    bond = FixedRateBond(face_value=1000, coupon_rate=0.06, maturity=2, frequency=2)
    sched = bond.cash_flows()
    assert len(sched) == 4
    assert sched.flows[0].amount == pytest.approx(30.0)


def test_zero_coupon_single_flow():
    sched = ZeroCouponBond(face_value=1000, maturity=5).cash_flows()
    assert len(sched) == 1
    assert sched.flows[0].time == 5


def test_benefit_stream_growth():
    sched = benefit_stream(annual_payment=100, start_year=1, end_year=3, growth=0.10)
    amounts = [cf.amount for cf in sched.flows]
    assert amounts == pytest.approx([100.0, 110.0, 121.0])


def test_benefit_stream_inflation_indexation():
    sched = benefit_stream(
        annual_payment=100, start_year=1, end_year=3, growth=0.0, inflation=0.04
    )
    amounts = [cf.amount for cf in sched.flows]
    assert amounts == pytest.approx([100.0, 104.0, 108.16])


def test_cohort_calendar_years_are_normalized():
    from datetime import date

    from alm.application.mappers import cohort_to_schedule, normalize_cohort_horizon

    base = date.today().year
    start, end = normalize_cohort_horizon(float(base + 1), float(base + 10))
    assert start == pytest.approx(1.0)
    assert end == pytest.approx(10.0)

    cohort = type(
        "Cohort",
        (),
        {
            "annual_payment": 100_000,
            "start_year": float(base + 1),
            "end_year": float(base + 10),
            "growth_rate": 0.0,
        },
    )()
    sched = cohort_to_schedule(cohort, expected_inflation=0.0)
    assert [cf.time for cf in sched.flows] == pytest.approx(list(range(1, 11)))
    assert len(sched.flows) == 10


def test_surplus_runoff_projection_amortizes_liabilities():
    from alm.domain.finance.balance import Balance
    from alm.domain.finance.cashflows import CashFlowSchedule
    from alm.domain.finance.projection import surplus_runoff_projection
    from alm.domain.finance.yield_curve import YieldCurve

    curve = YieldCurve.flat(0.10)
    liabilities = benefit_stream(annual_payment=100.0, start_year=1, end_year=5)
    # Assets: a single lump sum exceeding the liabilities PV (funded plan).
    assets = CashFlowSchedule.from_pairs([(0.0, 500.0)])
    balance = Balance(assets=assets, liabilities=liabilities)

    rows = surplus_runoff_projection(balance, curve)
    assert rows[0].year == 0
    assert rows[-1].year == 5
    # Benefits are echoed per year.
    assert rows[1].benefit == pytest.approx(100.0)
    # Liabilities amortise toward ~0 once every benefit is paid.
    assert rows[-1].liabilities == pytest.approx(0.0, abs=1e-6)
    # Funded surplus compounds at the representative rate (benefits net out).
    assert rows[1].surplus == pytest.approx(rows[0].surplus * (1.0 + 0.10), rel=1e-6)
    assert rows[1].surplus_change == pytest.approx(rows[1].surplus - rows[0].surplus, rel=1e-9)


def test_surplus_runoff_projection_pays_year_zero_benefit():
    """A benefit scheduled at year 0 must not be dropped from the run-off."""
    from alm.domain.finance.balance import Balance
    from alm.domain.finance.cashflows import CashFlowSchedule
    from alm.domain.finance.projection import surplus_runoff_projection
    from alm.domain.finance.yield_curve import YieldCurve

    from alm.domain.finance.pricing import present_value

    curve = YieldCurve.flat(0.10)
    liabilities = benefit_stream(annual_payment=100.0, start_year=0, end_year=3)
    assets = CashFlowSchedule.from_pairs([(0.0, 1000.0)])
    balance = Balance(assets=assets, liabilities=liabilities)

    rows = surplus_runoff_projection(balance, curve)
    assert rows[0].year == 0
    assert rows[0].benefit == pytest.approx(100.0)
    # Baseline surplus still equals assets_pv - liabilities_pv (year-0 payment nets out).
    assert rows[0].surplus == pytest.approx(1000.0 - present_value(liabilities, curve), rel=1e-9)


def test_inflation_linked_bond_indexes_coupon_and_principal():
    bond = InflationLinkedBond(
        face_value=1000,
        real_coupon_rate=0.06,
        maturity=2,
        expected_inflation=0.04,
        frequency=1,
    )
    sched = bond.cash_flows()
    assert sched.flows[0].amount == pytest.approx(60 * 1.04)
    assert sched.flows[1].amount == pytest.approx((60 + 1000) * 1.04**2)


def test_combine_aggregates_same_tenor():
    a = ZeroCouponBond(face_value=100, maturity=2).cash_flows()
    b = ZeroCouponBond(face_value=50, maturity=2).cash_flows()
    merged = combine([a, b])
    assert len(merged) == 1
    assert merged.flows[0].amount == pytest.approx(150.0)


def test_invalid_bond_raises():
    with pytest.raises(ValueError):
        FixedRateBond(face_value=1000, coupon_rate=0.05, maturity=0).cash_flows()


def test_sample_covariance_is_symmetric():
    rng = np.random.default_rng(1)
    returns = rng.normal(0, 0.01, size=(100, 4))
    cov = sample_covariance(returns)
    assert cov.shape == (4, 4)
    assert np.allclose(cov, cov.T)


def test_tesouro_classifier_maps_titles():
    assert _classify_tesouro("Tesouro IPCA+ 2035", 0.06)[0] == "inflation_linked_bond"
    assert _classify_tesouro("Tesouro IPCA+ com Juros Semestrais 2040", 0.058) == (
        "inflation_linked_bond",
        0.058,
        2,
    )
    assert _classify_tesouro("Tesouro Prefixado 2027", 0.11)[0] == "zero_coupon_bond"
    assert _classify_tesouro("Tesouro Prefixado com Juros Semestrais 2033", 0.12) == (
        "fixed_rate_bond",
        0.12,
        2,
    )
    assert _classify_tesouro("Tesouro Selic 2029", 0.0)[0] == "fixed_rate_bond"


def test_tesouro_selects_price_csv_resource():
    resources = [
        {"format": "PDF", "name": "Manual", "url": "http://x/manual.pdf"},
        {"format": "CSV", "name": "VendasTesouroDireto", "url": "http://x/vendas.csv"},
        {"format": "CSV", "name": "PrecoTaxaTesouroDireto", "url": "http://x/preco.csv"},
    ]
    assert TesouroProvider._select_csv_resource(resources) == "http://x/preco.csv"
    # Falls back to the first CSV when the canonical name is absent.
    assert TesouroProvider._select_csv_resource(resources[:2]) == "http://x/vendas.csv"
    assert TesouroProvider._select_csv_resource([]) is None


def test_parse_br_number_handles_brazilian_format():
    assert _parse_br_number("1.234,56") == pytest.approx(1234.56)
    assert _parse_br_number("6,00") == pytest.approx(6.0)
    assert _parse_br_number("invalid") == 0.0


def test_bacen_snapshot_from_rates_is_deterministic():
    snap = BacenSgsProvider._snapshot_from_rates(selic_rate=0.105, inflation_rate=0.045)
    assert snap.selic_rate == pytest.approx(0.105)
    assert snap.inflation_rate == pytest.approx(0.045)
    assert {"1", "5", "10"}.issubset(snap.curve)


def test_b3_covariance_math_on_history():
    # conftest patches `_fetch_quote` at the HTTP boundary, so the real
    # covariance computation runs against fixture price histories.
    mean, cov, cols = B3EquityProvider().covariance(["PETR4", "VALE3"])
    assert cols == ["PETR4", "VALE3"]
    assert cov.shape == (2, 2)
    assert np.allclose(cov, cov.T)
