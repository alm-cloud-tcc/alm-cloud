"""Tests for portfolio-level Markowitz input construction."""

from __future__ import annotations

from unittest.mock import patch

import numpy as np
import pytest

from alm.application.portfolio_optimization import build_portfolio_markowitz_inputs
from alm.infrastructure.db.models import Instrument
from conftest import _fake_b3_fetch_quote, _fake_tesouro_csv_rows


def _inst(name: str, market: str, ticker: str | None = None) -> Instrument:
    return Instrument(
        name=name,
        market=market,
        ticker=ticker,
        face_value=1000,
        maturity_years=5 if market == "tesouro" else 0,
    )


def test_build_inputs_requires_two_assets():
    with pytest.raises(ValueError, match="ao menos 2"):
        build_portfolio_markowitz_inputs([_inst("PETR4", "b3_equity", "PETR4")])


def test_build_inputs_combines_tesouro_and_b3():
    instruments = [
        _inst("Tesouro IPCA+ 2035", "tesouro", "Tesouro_IPCA+_2035"),
        _inst("Tesouro Prefixado 2029", "tesouro", "Tesouro_Prefixado_2029"),
        _inst("Petrobras PN", "b3_equity", "PETR4"),
        _inst("Vale ON", "b3_equity", "VALE3"),
    ]
    with (
        patch(
            "alm.infrastructure.market_data.TesouroProvider._fetch_csv_rows",
            side_effect=_fake_tesouro_csv_rows,
        ),
        patch(
            "alm.infrastructure.market_data.B3EquityProvider._fetch_quote",
            side_effect=_fake_b3_fetch_quote,
        ),
    ):
        inputs = build_portfolio_markowitz_inputs(instruments)
    assert len(inputs.asset_names) == 4
    assert inputs.covariance.shape == (4, 4)
    assert np.allclose(inputs.covariance, inputs.covariance.T)
    assert "Tesouro" in inputs.source_metadata["return_source"]
    assert "B3" in inputs.source_metadata["return_source"]
