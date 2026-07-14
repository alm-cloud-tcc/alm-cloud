"""Tests for the liquidity ladder (Epic E9).

The domain tests compute the ladder from a small, fully controlled balance and
compare it against an independently computed reference (H1). The API tests check
the endpoints and the audit-trail integration (H3).
"""

from __future__ import annotations

import json

import pytest

from alm.domain.finance.balance import Balance
from alm.domain.finance.cashflows import CashFlowSchedule
from alm.domain.finance.liquidity import liquidity_ladder, liquidity_summary


def _balance(assets, liabilities) -> Balance:
    return Balance(
        assets=CashFlowSchedule.from_pairs(assets),
        liabilities=CashFlowSchedule.from_pairs(liabilities),
    )


# --------------------------------------------------------------------------- #
# Domain (numerical reference)
# --------------------------------------------------------------------------- #
@pytest.mark.numerical
def test_ladder_matches_manual_reference():
    balance = _balance([(1, 100), (2, 1100)], [(1, 500), (2, 500)])
    rows = liquidity_ladder(balance)

    assert len(rows) == 2
    assert rows[0].period == pytest.approx(1.0)
    assert rows[0].inflows == pytest.approx(100.0, rel=1e-12)
    assert rows[0].outflows == pytest.approx(500.0, rel=1e-12)
    assert rows[0].net == pytest.approx(-400.0, rel=1e-12)
    assert rows[0].cumulative_net == pytest.approx(-400.0, rel=1e-12)
    assert rows[0].coverage_ratio == pytest.approx(0.2, rel=1e-12)
    assert rows[0].shortfall is True

    assert rows[1].net == pytest.approx(600.0, rel=1e-12)
    assert rows[1].cumulative_net == pytest.approx(200.0, rel=1e-12)
    assert rows[1].coverage_ratio == pytest.approx(2.2, rel=1e-12)
    assert rows[1].shortfall is False


@pytest.mark.numerical
def test_summary_indicators():
    balance = _balance([(1, 100), (2, 1100)], [(1, 500), (2, 500)])
    summary = liquidity_summary(liquidity_ladder(balance))

    assert summary["total_inflows"] == pytest.approx(1200.0, rel=1e-12)
    assert summary["total_outflows"] == pytest.approx(1000.0, rel=1e-12)
    assert summary["total_coverage_ratio"] == pytest.approx(1.2, rel=1e-12)
    assert summary["shortfall_periods"] == 1
    assert summary["first_shortfall_period"] == pytest.approx(1.0)
    assert summary["min_coverage_ratio"] == pytest.approx(0.2, rel=1e-12)
    assert summary["horizon"] == pytest.approx(2.0)


@pytest.mark.numerical
def test_spot_holdings_at_time_zero_are_excluded():
    # A large spot holding at t=0 must not enter the timed ladder.
    with_spot = _balance([(0, 1_000_000), (1, 100), (2, 1100)], [(1, 500), (2, 500)])
    without_spot = _balance([(1, 100), (2, 1100)], [(1, 500), (2, 500)])
    assert [r.as_dict() for r in liquidity_ladder(with_spot)] == [
        r.as_dict() for r in liquidity_ladder(without_spot)
    ]


@pytest.mark.numerical
def test_fractional_times_are_bucketed_by_period():
    balance = _balance([(0.5, 50), (1.0, 50)], [(1, 80)])
    rows = liquidity_ladder(balance)
    assert len(rows) == 1
    assert rows[0].period == pytest.approx(1.0)
    assert rows[0].inflows == pytest.approx(100.0, rel=1e-12)
    assert rows[0].outflows == pytest.approx(80.0, rel=1e-12)
    assert rows[0].coverage_ratio == pytest.approx(1.25, rel=1e-12)


@pytest.mark.numerical
def test_horizon_truncates_periods():
    balance = _balance([(1, 100), (2, 1100)], [(1, 500), (2, 500)])
    rows = liquidity_ladder(balance, horizon=1)
    assert [r.period for r in rows] == [pytest.approx(1.0)]


@pytest.mark.numerical
def test_coverage_ratio_is_none_without_outflows():
    balance = _balance([(1, 100)], [(2, 50)])
    rows = liquidity_ladder(balance)
    assert rows[0].period == pytest.approx(1.0)
    assert rows[0].coverage_ratio is None
    assert rows[0].shortfall is False
    assert rows[1].coverage_ratio == pytest.approx(0.0)
    assert rows[1].shortfall is True


@pytest.mark.numerical
def test_non_positive_bucket_width_raises():
    balance = _balance([(1, 100)], [(1, 50)])
    with pytest.raises(ValueError):
        liquidity_ladder(balance, bucket_width=0)


@pytest.mark.numerical
def test_ladder_row_is_json_serialisable():
    balance = _balance([(1, 100)], [(2, 50)])
    payload = [r.as_dict() for r in liquidity_ladder(balance)]
    # Must round-trip through JSON (coverage_ratio may be null).
    assert json.loads(json.dumps(payload)) == payload


# --------------------------------------------------------------------------- #
# API (integration)
# --------------------------------------------------------------------------- #
@pytest.mark.integration
def test_liquidity_ladder_endpoint(client, auth_headers):
    payload = {
        "assets": [{"time": 1, "amount": 100}, {"time": 2, "amount": 1100}],
        "liabilities": [{"time": 1, "amount": 500}, {"time": 2, "amount": 500}],
    }
    resp = client.post("/api/v1/liquidity/ladder", json=payload, headers=auth_headers)
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["ladder"][0]["outflows"] == pytest.approx(500.0)
    assert data["ladder"][0]["shortfall"] is True
    assert data["summary"]["shortfall_periods"] == 1


@pytest.mark.integration
def test_liquidity_persisted_records_audit_run(client, auth_headers):
    portfolio = client.get("/api/v1/portfolios", headers=auth_headers).json()[0]
    cohort = client.get("/api/v1/liabilities", headers=auth_headers).json()[0]
    assumption = client.get("/api/v1/assumptions", headers=auth_headers).json()[0]
    query = {
        "portfolio_id": portfolio["id"],
        "liability_cohort_id": cohort["id"],
        "assumption_set_id": assumption["id"],
    }
    resp = client.post("/api/v1/liquidity/ladder/persisted", json=query, headers=auth_headers)
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert "ladder" in data and "summary" in data

    runs = client.get("/api/v1/dashboard/runs", headers=auth_headers).json()
    assert any(r["kind"] == "liquidity_ladder" for r in runs)
