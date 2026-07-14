"""Checks that the feature panel is well formed and leakage-free."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from alm.research.forecasting.features import build_panel, feature_columns

pytestmark = pytest.mark.numerical


@pytest.fixture
def synthetic() -> tuple[pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(7)
    idx = pd.bdate_range("2018-01-01", periods=400)
    assets = ["AAA3", "BBB3", "CCC3"]
    rets = rng.normal(scale=0.015, size=(idx.size, len(assets)))
    prices = pd.DataFrame(100.0 * np.exp(np.cumsum(rets, axis=0)), index=idx, columns=assets)
    prices.index.name = "date"
    selic = pd.Series(0.10, index=idx, name="selic")
    ipca = pd.Series(0.004, index=idx, name="ipca")
    macro = pd.concat([selic, ipca], axis=1)
    macro.index.name = "date"
    return prices, macro


def test_columns_present(synthetic) -> None:
    prices, macro = synthetic
    panel = build_panel(prices, macro, horizon=1)
    for col in ["date", "asset", "target", "base_price", *feature_columns()]:
        assert col in panel.columns


def test_no_nans_in_features_or_target(synthetic) -> None:
    prices, macro = synthetic
    panel = build_panel(prices, macro, horizon=5)
    assert not panel[feature_columns() + ["target"]].isna().any().any()


def test_target_is_forward_log_return(synthetic) -> None:
    prices, macro = synthetic
    horizon = 5
    panel = build_panel(prices, macro, horizon=horizon)
    logp = np.log(prices)
    sample = panel.sample(20, random_state=7)
    for _, row in sample.iterrows():
        asset, d = row["asset"], pd.Timestamp(row["date"])
        pos = logp.index.get_loc(d)
        expected = logp[asset].iloc[pos + horizon] - logp[asset].iloc[pos]
        assert row["target"] == pytest.approx(expected, rel=1e-9, abs=1e-12)


def test_current_return_feature_matches_prices(synthetic) -> None:
    prices, macro = synthetic
    panel = build_panel(prices, macro, horizon=1)
    logp = np.log(prices)
    sample = panel.sample(20, random_state=11)
    for _, row in sample.iterrows():
        asset, d = row["asset"], pd.Timestamp(row["date"])
        pos = logp.index.get_loc(d)
        expected = logp[asset].iloc[pos] - logp[asset].iloc[pos - 1]
        assert row["ret_0"] == pytest.approx(expected, rel=1e-9, abs=1e-12)


def test_lag_feature_uses_only_past(synthetic) -> None:
    prices, macro = synthetic
    panel = build_panel(prices, macro, horizon=1)
    logp = np.log(prices)
    r1 = logp.diff()
    sample = panel.sample(20, random_state=13)
    for _, row in sample.iterrows():
        asset, d = row["asset"], pd.Timestamp(row["date"])
        pos = r1.index.get_loc(d)
        # ret_lag_1 must equal the one-day return observed at t-1
        assert row["ret_lag_1"] == pytest.approx(r1[asset].iloc[pos - 1], rel=1e-9, abs=1e-12)
