"""Test configuration and shared fixtures.

Uses an isolated temporary SQLite database (configured *before* importing the
application so the module-level engine binds to it) and exposes an authenticated
HTTP client for integration tests.

The app is now **live-only** (no offline market-data fallback), so tests mock the
market-data providers (Bacen, Tesouro, B3/brapi) to stay hermetic - no network.
Portfolios are no longer seeded; a ``seed_portfolio`` fixture builds one from
real-security-shaped instruments (bonds + B3 equities) via the public API.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest

_TMP_DB = Path(tempfile.gettempdir()) / "alm_test.db"
os.environ["ALM_DATABASE_URL"] = f"sqlite:///{_TMP_DB}"
os.environ["ALM_SECRET_KEY"] = "test-secret-key"
os.environ["ALM_SEED_ADMIN_EMAIL"] = "admin@alm.local"
os.environ["ALM_SEED_ADMIN_PASSWORD"] = "admin123"


# --- Deterministic fixtures standing in for the live providers ------------- #
def _fake_bacen_snapshot():
    from alm.infrastructure.market_data import BacenSgsProvider

    return BacenSgsProvider._snapshot_from_rates(selic_rate=0.105, inflation_rate=0.045)


def _fake_tesouro_csv_rows(self=None):
    from datetime import date, timedelta

    rows = []
    start = date(2024, 1, 1)
    for offset in range(90):
        base = (start + timedelta(days=offset)).strftime("%d/%m/%Y")
        day = offset + 1
        rows.append(
            {
                "Tipo Titulo": "Tesouro IPCA+",
                "Data Vencimento": "15/05/2035",
                "Data Base": base,
                "Taxa Compra Manha": "6,00",
                "PU Compra Manha": f"{3500 + day * 2},00",
            }
        )
        rows.append(
            {
                "Tipo Titulo": "Tesouro Prefixado",
                "Data Vencimento": "01/01/2029",
                "Data Base": base,
                "Taxa Compra Manha": "11,00",
                "PU Compra Manha": f"{780 + day},50",
            }
        )
    return rows


def _fake_tesouro_rows(self=None):
    # Latest snapshot rows for catalog/search endpoints.
    latest = {}
    for row in _fake_tesouro_csv_rows():
        key = f"{row['Tipo Titulo']}|{row['Data Vencimento']}"
        prev = latest.get(key)
        if prev is None or row["Data Base"] > prev["Data Base"]:
            latest[key] = row
    return list(latest.values())


def _fake_b3_search(query: str, limit: int = 20):
    from alm.infrastructure.market_data import Security

    universe = [
        Security("b3_equity", "PETR4", "Petrobras PN", "equity_spot", 38.0),
        Security("b3_equity", "VALE3", "Vale ON", "equity_spot", 65.0),
        Security("b3_equity", "ITUB4", "Itau Unibanco PN", "equity_spot", 32.0),
    ]
    q = query.upper()
    return [s for s in universe if q in s.ticker or q in s.name.upper()] or universe


def _fake_b3_fetch_quote(tickers, extra):
    # brapi-shaped results with historical closes + last price, so the real
    # covariance/quote math runs on fixtures. (No `self`: the patched class
    # attribute is a plain mock and is not bound as a method.)
    rng = np.random.default_rng(7)
    results = []
    for i, t in enumerate(tickers):
        base = 30.0 + 10.0 * i
        closes = list(base + np.cumsum(rng.normal(0.0, 0.4, size=90)))
        results.append(
            {
                "symbol": t,
                "regularMarketPrice": closes[-1],
                "historicalDataPrice": [{"close": c} for c in closes],
            }
        )
    return results


@pytest.fixture(scope="session", autouse=True)
def _mock_market_data():
    """Patch live providers at the HTTP boundary for the session (no network)."""
    with (
        patch(
            "alm.infrastructure.market_data.BacenSgsProvider.latest_snapshot",
            side_effect=lambda self=None: _fake_bacen_snapshot(),
            autospec=False,
        ),
        patch(
            "alm.infrastructure.market_data.TesouroProvider._fetch_csv_rows",
            side_effect=_fake_tesouro_csv_rows,
            autospec=False,
        ),
        patch(
            "alm.infrastructure.market_data.TesouroProvider._fetch_latest_rows",
            side_effect=_fake_tesouro_rows,
            autospec=False,
        ),
        patch(
            "alm.infrastructure.market_data.B3EquityProvider.search_equities",
            side_effect=lambda query, limit=20: _fake_b3_search(query, limit),
            autospec=False,
        ),
        patch(
            "alm.infrastructure.market_data.B3EquityProvider._fetch_quote",
            side_effect=_fake_b3_fetch_quote,
            autospec=False,
        ),
    ):
        yield


@pytest.fixture(scope="session", autouse=True)
def _clean_db():
    if _TMP_DB.exists():
        _TMP_DB.unlink()
    yield
    if _TMP_DB.exists():
        _TMP_DB.unlink()


@pytest.fixture(scope="session")
def client(_mock_market_data, _clean_db):
    from fastapi.testclient import TestClient

    from alm.main import app

    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def auth_headers(client):
    resp = client.post(
        "/api/v1/auth/login",
        data={"username": "admin@alm.local", "password": "admin123"},
    )
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="session", autouse=True)
def seed_portfolio(client, auth_headers):
    """Create one real-asset-shaped portfolio (2 bonds + 2 B3 equities)."""
    payload = {
        "name": "Carteira BD (teste)",
        "description": "Portfolio de teste com titulos e acoes.",
        "instruments": [
            {
                "name": "Tesouro IPCA+ 2035",
                "instrument_type": "inflation_linked_bond",
                "asset_class": "renda_fixa",
                "market": "tesouro",
                "ticker": "Tesouro_IPCA+_2035",
                "face_value": 1_000_000,
                "coupon_rate": 0.06,
                "maturity_years": 6,
                "frequency": 1,
                "quantity": 1,
            },
            {
                "name": "Tesouro Prefixado 2029",
                "instrument_type": "zero_coupon_bond",
                "asset_class": "renda_fixa",
                "market": "tesouro",
                "ticker": "Tesouro_Prefixado_2029",
                "face_value": 2_000_000,
                "coupon_rate": 0,
                "maturity_years": 3,
                "frequency": 1,
                "quantity": 1,
            },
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
                "quantity": 10_000,
            },
            {
                "name": "Vale ON",
                "instrument_type": "equity_spot",
                "asset_class": "renda_variavel",
                "market": "b3_equity",
                "ticker": "VALE3",
                "face_value": 65.0,
                "coupon_rate": 0,
                "maturity_years": 0,
                "frequency": 1,
                "quantity": 5_000,
            },
        ],
    }
    resp = client.post("/api/v1/portfolios", json=payload, headers=auth_headers)
    assert resp.status_code == 201, resp.text
    return resp.json()
