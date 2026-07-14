"""Integration tests across the API layers.

These exercise the full FastAPI stack against the seeded SQLite database and
verify behaviour through the public contract, including dashboard/calc-engine
consistency and the audit trail.
"""

from __future__ import annotations

import pytest

pytestmark = pytest.mark.integration

CURVE = {"points": [{"tenor": 1, "rate": 0.10}, {"tenor": 2, "rate": 0.11}, {"tenor": 5, "rate": 0.12}]}
BALANCE = {
    "assets": [{"time": 1, "amount": 200}, {"time": 5, "amount": 1200}],
    "liabilities": [{"time": 2, "amount": 300}, {"time": 6, "amount": 900}],
    "curve": CURVE,
}


def test_health_and_ready(client):
    assert client.get("/api/v1/health").json()["status"] == "ok"
    assert client.get("/api/v1/ready").json()["status"] == "ready"


def test_login_required(client):
    resp = client.post("/api/v1/interest-rate/present-value", json={"cash_flows": [{"time": 1, "amount": 100}], "curve": CURVE})
    assert resp.status_code == 401


def test_present_value_endpoint(client, auth_headers):
    body = {"cash_flows": [{"time": 1, "amount": 1000}, {"time": 2, "amount": 1000}], "curve": CURVE}
    resp = client.post("/api/v1/interest-rate/present-value", json=body, headers=auth_headers)
    assert resp.status_code == 200
    expected = 1000 / 1.10 + 1000 / 1.11**2
    assert resp.json()["present_value"] == pytest.approx(expected, rel=1e-9)


def test_duration_endpoint(client, auth_headers):
    body = {"cash_flows": [{"time": 1, "amount": 50}, {"time": 2, "amount": 50}, {"time": 3, "amount": 1050}], "curve": {"points": [{"tenor": 1, "rate": 0.05}, {"tenor": 3, "rate": 0.05}]}}
    resp = client.post("/api/v1/interest-rate/duration", json=body, headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["macaulay_duration"] == pytest.approx(2.85941, rel=1e-3)


def test_balance_metrics_endpoint(client, auth_headers):
    resp = client.post("/api/v1/interest-rate/balance-metrics", json=BALANCE, headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["surplus"] == pytest.approx(data["assets_pv"] - data["liabilities_pv"], rel=1e-9)


def test_sensitivity_endpoint(client, auth_headers):
    body = {**BALANCE, "shifts_bps": [-100, 0, 100]}
    resp = client.post("/api/v1/interest-rate/sensitivity", json=body, headers=auth_headers)
    assert resp.status_code == 200
    rows = resp.json()
    assert len(rows) == 3
    zero = next(r for r in rows if r["shift_bps"] == 0)
    assert zero["surplus_change"] == pytest.approx(0.0, abs=1e-6)


def test_selic_and_adverse_endpoints(client, auth_headers):
    selic = client.post("/api/v1/scenarios/selic", json=BALANCE, headers=auth_headers)
    assert selic.status_code == 200
    assert len(selic.json()) == 7
    adverse = client.post("/api/v1/scenarios/adverse", json=BALANCE, headers=auth_headers)
    assert adverse.status_code == 200
    assert {r["key"] for r in adverse.json()} == {"alta_juros", "steepener", "choque_inflacao"}


def test_markowitz_endpoint(client, auth_headers):
    body = {
        "covariance": [[0.04, 0.006, 0.002], [0.006, 0.0225, 0.001], [0.002, 0.001, 0.01]],
        "expected_returns": [0.12, 0.10, 0.07],
        "target_return": 0.10,
        "long_only": True,
    }
    resp = client.post("/api/v1/optimization/markowitz", json=body, headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert sum(data["weights"]) == pytest.approx(1.0, abs=1e-5)
    assert data["expected_return"] == pytest.approx(0.10, abs=1e-3)


def test_markowitz_from_persisted_portfolio(client, auth_headers, seed_portfolio):
    portfolio = seed_portfolio
    optimizable = [i for i in portfolio["instruments"] if i["market"] in ("b3_equity", "tesouro")]
    body = {"portfolio_id": portfolio["id"], "max_weight": 0.7}
    resp = client.post("/api/v1/optimization/markowitz/portfolio", json=body, headers=auth_headers)
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert len(data["weights"]) == len(optimizable)
    assert sum(data["weights"]) == pytest.approx(1.0, abs=1e-5)
    assert all(0 <= w <= 0.7 + 1e-8 for w in data["weights"])
    assert "return_source" in data["source_metadata"]
    assert "Tesouro" in data["source_metadata"]["return_source"]
    assert "offline" not in data["source_metadata"]

    runs = client.get("/api/v1/dashboard/runs", headers=auth_headers).json()
    assert any(r["kind"] == "optimization_markowitz_portfolio" for r in runs)


def test_immunization_from_persisted_portfolio(client, auth_headers, seed_portfolio):
    portfolio = seed_portfolio
    liabilities = client.get("/api/v1/liabilities", headers=auth_headers).json()
    assumptions = client.get("/api/v1/assumptions", headers=auth_headers).json()
    body = {
        "portfolio_id": portfolio["id"],
        "liability_cohort_id": liabilities[-1]["id"],
        "assumption_set_id": assumptions[-1]["id"],
        "max_weight": 0.8,
    }
    resp = client.post("/api/v1/optimization/immunization", json=body, headers=auth_headers)
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["assets"], "expected per-asset allocation rows"
    total = sum(a["optimal_weight"] for a in data["assets"])
    assert total == pytest.approx(1.0, abs=1e-5)
    assert all(a["optimal_weight"] <= 0.8 + 1e-6 for a in data["assets"])
    # Immunisation should not worsen surplus volatility.
    assert data["surplus_volatility_after"] <= data["surplus_volatility_before"] + 1e-3

    runs = client.get("/api/v1/dashboard/runs", headers=auth_headers).json()
    assert any(r["kind"] == "optimization_immunization" for r in runs)


def test_seeded_catalog_present(client, auth_headers):
    portfolios = client.get("/api/v1/portfolios", headers=auth_headers).json()
    liabilities = client.get("/api/v1/liabilities", headers=auth_headers).json()
    assumptions = client.get("/api/v1/assumptions", headers=auth_headers).json()
    # Portfolios come from the seed_portfolio fixture; liabilities are seeded;
    # the base assumption is imported from (mocked) Bacen at startup.
    assert portfolios and liabilities and assumptions


def test_assumption_versioning(client, auth_headers):
    payload = {"name": "Premissas teste", "curve": {"1": 0.1, "5": 0.12}}
    v1 = client.post("/api/v1/assumptions", json=payload, headers=auth_headers).json()
    v2 = client.post("/api/v1/assumptions", json=payload, headers=auth_headers).json()
    assert v2["version"] == v1["version"] + 1


def test_portfolio_update_replaces_instruments(client, auth_headers):
    created = client.post(
        "/api/v1/portfolios",
        json={
            "name": "Carteira editável",
            "description": "original",
            "instruments": [
                {
                    "name": "Tesouro Prefixado 2027",
                    "instrument_type": "zero_coupon_bond",
                    "asset_class": "renda_fixa",
                    "market": "tesouro",
                    "ticker": "LTN2027",
                    "face_value": 1000,
                    "coupon_rate": 0,
                    "maturity_years": 3,
                    "frequency": 1,
                    "quantity": 5,
                }
            ],
        },
        headers=auth_headers,
    ).json()

    resp = client.put(
        f"/api/v1/portfolios/{created['id']}",
        json={
            "name": "Carteira editada",
            "description": "atualizada",
            "instruments": [
                {
                    "name": "Petrobras PN",
                    "instrument_type": "equity_spot",
                    "asset_class": "renda_variavel",
                    "market": "b3_equity",
                    "ticker": "PETR4",
                    "face_value": 38.0,
                    "coupon_rate": 0,
                    "maturity_years": 0,
                    "frequency": 1,
                    "quantity": 100,
                }
            ],
        },
        headers=auth_headers,
    )
    assert resp.status_code == 200, resp.text
    updated = resp.json()
    assert updated["name"] == "Carteira editada"
    assert updated["description"] == "atualizada"
    assert len(updated["instruments"]) == 1
    assert updated["instruments"][0]["ticker"] == "PETR4"


def test_portfolio_update_missing_returns_404(client, auth_headers):
    resp = client.put(
        "/api/v1/portfolios/999999",
        json={"name": "x", "instruments": []},
        headers=auth_headers,
    )
    assert resp.status_code == 404


def test_liability_update_and_delete(client, auth_headers):
    created = client.post(
        "/api/v1/liabilities",
        json={
            "name": "Massa editável",
            "participants": 10,
            "avg_benefit": 12000,
            "annual_payment": 120000,
            "start_year": 1,
            "end_year": 20,
            "growth_rate": 0.02,
        },
        headers=auth_headers,
    ).json()

    updated = client.put(
        f"/api/v1/liabilities/{created['id']}",
        json={
            "name": "Massa editada",
            "participants": 15,
            "avg_benefit": 13000,
            "annual_payment": 195000,
            "start_year": 2,
            "end_year": 25,
            "growth_rate": 0.03,
        },
        headers=auth_headers,
    )
    assert updated.status_code == 200, updated.text
    body = updated.json()
    assert body["name"] == "Massa editada"
    assert body["participants"] == 15
    assert body["annual_payment"] == pytest.approx(195000)

    deleted = client.delete(f"/api/v1/liabilities/{created['id']}", headers=auth_headers)
    assert deleted.status_code == 204
    assert client.get(f"/api/v1/liabilities/{created['id']}", headers=auth_headers).status_code == 404


def test_assumption_delete(client, auth_headers):
    created = client.post(
        "/api/v1/assumptions",
        json={"name": "Premissas descartáveis", "curve": {"1": 0.1, "5": 0.12}},
        headers=auth_headers,
    ).json()
    resp = client.delete(f"/api/v1/assumptions/{created['id']}", headers=auth_headers)
    assert resp.status_code == 204
    assert client.get(f"/api/v1/assumptions/{created['id']}", headers=auth_headers).status_code == 404


def test_import_public_assumptions(client, auth_headers):
    payload = {"name": "Premissas Bacen teste"}
    resp = client.post("/api/v1/market-data/assumptions", json=payload, headers=auth_headers)
    assert resp.status_code == 201
    data = resp.json()
    assert data["assumption"]["name"] == payload["name"]
    assert data["assumption"]["version"] == 1
    assert data["assumption"]["selic_rate"] == pytest.approx(0.105)
    assert data["assumption"]["inflation_rate"] == pytest.approx(0.045)
    assert "selic" in data["source_metadata"]
    assert "1" in data["assumption"]["curve"]


def test_bacen_snapshot_preview(client, auth_headers):
    resp = client.get("/api/v1/market-data/bacen-snapshot", headers=auth_headers)
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["selic_rate"] == pytest.approx(0.105)
    assert data["inflation_rate"] == pytest.approx(0.045)
    assert "1" in data["curve"]
    assert "selic" in data["sources"]


def test_dashboard_matches_calc_engine(client, auth_headers):
    """Dashboard metrics are identical to the calculation engine output."""
    portfolio = client.get("/api/v1/portfolios", headers=auth_headers).json()[0]
    cohort = client.get("/api/v1/liabilities", headers=auth_headers).json()[0]
    assumption = client.get("/api/v1/assumptions", headers=auth_headers).json()[0]
    query = {
        "portfolio_id": portfolio["id"],
        "liability_cohort_id": cohort["id"],
        "assumption_set_id": assumption["id"],
    }
    resp = client.post("/api/v1/dashboard", json=query, headers=auth_headers)
    assert resp.status_code == 200
    run = resp.json()
    metrics = run["results"]["metrics"]

    # Recompute via the raw calculation engine using the same inputs and assert
    # numerical identity (no observable difference).
    from alm.application.mappers import (
        assumption_to_curve,
        cohort_to_schedule,
        portfolio_to_schedule,
    )
    from alm.domain.finance.balance import Balance
    from alm.infrastructure.db.session import SessionLocal
    from alm.infrastructure.repositories import (
        AssumptionRepository,
        LiabilityRepository,
        PortfolioRepository,
    )

    with SessionLocal() as s:
        persisted_assumption = AssumptionRepository(s).get(assumption["id"])
        expected_inflation = float(persisted_assumption.inflation_rate or 0.0)
        bal = Balance(
            assets=portfolio_to_schedule(
                PortfolioRepository(s).get(portfolio["id"]),
                expected_inflation=expected_inflation,
            ),
            liabilities=cohort_to_schedule(
                LiabilityRepository(s).get(cohort["id"]),
                expected_inflation=expected_inflation,
            ),
        )
        curve = assumption_to_curve(persisted_assumption)
    direct = bal.metrics(curve)
    assert metrics["assets_pv"] == pytest.approx(direct.assets_pv, rel=1e-12)
    assert metrics["liabilities_pv"] == pytest.approx(direct.liabilities_pv, rel=1e-12)
    assert metrics["net_duration"] == pytest.approx(direct.net_duration, rel=1e-12)


def test_persisted_interest_rate_and_scenario_routes(client, auth_headers):
    portfolio = client.get("/api/v1/portfolios", headers=auth_headers).json()[0]
    cohort = client.get("/api/v1/liabilities", headers=auth_headers).json()[0]
    assumption = client.get("/api/v1/assumptions", headers=auth_headers).json()[0]
    query = {
        "portfolio_id": portfolio["id"],
        "liability_cohort_id": cohort["id"],
        "assumption_set_id": assumption["id"],
    }

    metrics = client.post(
        "/api/v1/interest-rate/balance-metrics/persisted",
        json=query,
        headers=auth_headers,
    )
    assert metrics.status_code == 200
    assert metrics.json()["assets_pv"] > 0

    sensitivity = client.post(
        "/api/v1/interest-rate/sensitivity/persisted",
        json=query,
        headers=auth_headers,
    )
    assert sensitivity.status_code == 200
    assert len(sensitivity.json()) == 5

    selic = client.post("/api/v1/scenarios/selic/persisted", json=query, headers=auth_headers)
    adverse = client.post("/api/v1/scenarios/adverse/persisted", json=query, headers=auth_headers)
    assert selic.status_code == 200
    assert adverse.status_code == 200
    assert {r["key"] for r in adverse.json()} == {"alta_juros", "steepener", "choque_inflacao"}

    runs = client.get("/api/v1/dashboard/runs", headers=auth_headers).json()
    kinds = {r["kind"] for r in runs}
    assert "interest_rate_balance_metrics" in kinds
    assert "interest_rate_sensitivity" in kinds
    assert "scenario_selic" in kinds
    assert "scenario_adverse" in kinds


def test_audit_summary(client, auth_headers):
    portfolio = client.get("/api/v1/portfolios", headers=auth_headers).json()[0]
    cohort = client.get("/api/v1/liabilities", headers=auth_headers).json()[0]
    assumption = client.get("/api/v1/assumptions", headers=auth_headers).json()[0]
    query = {
        "portfolio_id": portfolio["id"],
        "liability_cohort_id": cohort["id"],
        "assumption_set_id": assumption["id"],
    }
    client.post("/api/v1/dashboard", json=query, headers=auth_headers)

    summary = client.get("/api/v1/dashboard/audit-summary", headers=auth_headers)
    assert summary.status_code == 200
    assert summary.json()["run_count"] >= 1
    assert summary.json()["application"] == "alm"


def test_calculation_runs_audit_trail(client, auth_headers):
    runs = client.get("/api/v1/dashboard/runs", headers=auth_headers).json()
    assert any(r["kind"] == "balance_dashboard" for r in runs)
    assert all(r["assumption_version"] is not None for r in runs if r["kind"] == "balance_dashboard")


# --------------------------------------------------------------------------- #
# Google (GCP) OIDC sign-in
# --------------------------------------------------------------------------- #
def test_auth_config_reflects_google_client_id(client, monkeypatch):
    from alm.config import get_settings

    settings = get_settings()

    monkeypatch.setattr(settings, "google_client_id", "")
    disabled = client.get("/api/v1/auth/config").json()
    assert disabled["google_enabled"] is False

    monkeypatch.setattr(settings, "google_client_id", "test-client.apps.googleusercontent.com")
    enabled = client.get("/api/v1/auth/config").json()
    assert enabled["google_enabled"] is True
    assert enabled["google_client_id"].endswith("googleusercontent.com")


def test_google_login_disabled_returns_503(client, monkeypatch):
    from alm.config import get_settings

    monkeypatch.setattr(get_settings(), "google_client_id", "")
    resp = client.post("/api/v1/auth/google", json={"credential": "irrelevant"})
    assert resp.status_code == 503


def test_google_login_provisions_viewer(client, monkeypatch):
    from alm.api.routers import auth as auth_router
    from alm.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "google_client_id", "test-client.apps.googleusercontent.com")
    monkeypatch.setattr(settings, "google_default_role", "viewer")

    fake_claims = {
        "email": "novo.usuario@example.com",
        "name": "Novo Usuario",
        "sub": "google-sub-123",
        "picture": "https://example.com/avatar.png",
    }
    monkeypatch.setattr(auth_router, "verify_google_id_token", lambda credential: fake_claims)

    resp = client.post("/api/v1/auth/google", json={"credential": "fake-google-token"})
    assert resp.status_code == 200, resp.text
    token = resp.json()
    assert token["role"] == "viewer"

    headers = {"Authorization": f"Bearer {token['access_token']}"}
    me = client.get("/api/v1/auth/me", headers=headers).json()
    assert me["email"] == "novo.usuario@example.com"
    assert me["role"] == "viewer"
    assert me["picture"] == "https://example.com/avatar.png"


def test_google_login_invalid_credential_returns_401(client, monkeypatch):
    from alm.api.routers import auth as auth_router
    from alm.config import get_settings

    monkeypatch.setattr(get_settings(), "google_client_id", "test-client.apps.googleusercontent.com")

    def _raise(credential: str):
        raise ValueError("Invalid Google credential.")

    monkeypatch.setattr(auth_router, "verify_google_id_token", _raise)
    resp = client.post("/api/v1/auth/google", json={"credential": "bad-token"})
    assert resp.status_code == 401


# --------------------------------------------------------------------------- #
# Real market securities (Tesouro + B3) and live-only failure handling
# --------------------------------------------------------------------------- #
def test_tesouro_securities_endpoint(client, auth_headers):
    resp = client.get("/api/v1/market-data/securities/tesouro", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data and all(s["market"] == "tesouro" for s in data)
    assert any(s["instrument_type"] == "inflation_linked_bond" for s in data)


def test_b3_search_endpoint(client, auth_headers):
    resp = client.get("/api/v1/market-data/securities/b3", params={"search": "PETR"}, headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data and all(s["market"] == "b3_equity" for s in data)
    assert all(s["instrument_type"] == "equity_spot" for s in data)


def test_portfolio_holds_real_securities(seed_portfolio):
    markets = {i["market"] for i in seed_portfolio["instruments"]}
    assert markets == {"tesouro", "b3_equity"}
    equity = next(i for i in seed_portfolio["instruments"] if i["market"] == "b3_equity")
    assert equity["ticker"] in {"PETR4", "VALE3"}
    assert equity["instrument_type"] == "equity_spot"


def test_market_data_failure_returns_502(client, auth_headers, monkeypatch):
    from alm.infrastructure.market_data import MarketDataError, TesouroProvider

    def _boom(self):
        raise MarketDataError("Tesouro indisponível.")

    monkeypatch.setattr(TesouroProvider, "list_securities", _boom)
    resp = client.get("/api/v1/market-data/securities/tesouro", headers=auth_headers)
    assert resp.status_code == 502
    assert "indispon" in resp.json()["detail"].lower()
