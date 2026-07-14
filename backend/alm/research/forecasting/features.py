"""Feature engineering for the forecasting panel (leakage-free).

Given a frame of daily closing prices (one column per asset) and a frame of
daily macro series, :func:`build_panel` produces a tidy supervised panel with
one row per (date, asset). Every predictor at time ``t`` is a function of
information available at or before ``t``; the target is the forward log return
over the next ``horizon`` trading days, which is realised only at ``t + horizon``.
Rows without a fully observed feature window or without a realised target are
dropped.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

RETURN_LAGS = (1, 2, 3, 5, 10)
ROLL_WINDOWS = (5, 21)


def feature_columns() -> list[str]:
    """Names of the predictor columns produced by :func:`build_panel`."""
    cols = ["ret_0"]
    cols += [f"ret_lag_{k}" for k in RETURN_LAGS]
    for w in ROLL_WINDOWS:
        cols += [f"roll_mean_{w}", f"roll_std_{w}"]
    cols += ["selic", "selic_chg", "ipca"]
    return cols


def _asset_frame(
    close: pd.Series, macro: pd.DataFrame, *, horizon: int
) -> pd.DataFrame:
    """Build the supervised rows for a single asset."""
    close = close.dropna().astype(float)
    logp = np.log(close)
    r1 = logp.diff()

    feat = pd.DataFrame(index=close.index)
    feat["ret_0"] = r1
    for k in RETURN_LAGS:
        feat[f"ret_lag_{k}"] = r1.shift(k)
    for w in ROLL_WINDOWS:
        feat[f"roll_mean_{w}"] = r1.rolling(w).mean()
        feat[f"roll_std_{w}"] = r1.rolling(w).std()

    # Macro predictors, aligned to the asset's trading dates (forward filled by
    # the caller); values are those known at t.
    macro_aligned = macro.reindex(close.index).ffill()
    feat["selic"] = macro_aligned["selic"]
    feat["selic_chg"] = macro_aligned["selic"].diff()
    feat["ipca"] = macro_aligned["ipca"]

    # Forward log return over `horizon` days: realised only at t + horizon.
    feat["target"] = logp.shift(-horizon) - logp
    # Base price at t, kept for reference (not a predictor).
    feat["base_price"] = close
    return feat


def build_panel(
    prices: pd.DataFrame, macro: pd.DataFrame, *, horizon: int
) -> pd.DataFrame:
    """Assemble the pooled (date, asset) panel for one horizon.

    ``prices`` is indexed by date with one column per asset; ``macro`` is indexed
    by date with columns ``selic`` and ``ipca``. Returns a long DataFrame with
    columns ``date``, ``asset``, ``target``, ``base_price`` and the predictors in
    :func:`feature_columns`, sorted by date then asset, with warmup and
    unrealised-target rows removed.
    """
    if horizon < 1:
        raise ValueError("horizon must be >= 1")
    for required in ("selic", "ipca"):
        if required not in macro.columns:
            raise ValueError(f"macro frame is missing column '{required}'")

    cols = feature_columns()
    parts: list[pd.DataFrame] = []
    for asset in prices.columns:
        feat = _asset_frame(prices[asset], macro, horizon=horizon)
        feat = feat.dropna(subset=cols + ["target"])
        if feat.empty:
            continue
        feat = feat.reset_index().rename(columns={feat.index.name or "index": "date"})
        if "date" not in feat.columns:
            feat = feat.rename(columns={feat.columns[0]: "date"})
        feat.insert(1, "asset", asset)
        parts.append(feat)

    if not parts:
        raise ValueError("no usable rows in the panel; check inputs and horizon")

    panel = pd.concat(parts, ignore_index=True)
    panel = panel.sort_values(["date", "asset"]).reset_index(drop=True)
    return panel


def latest_feature_rows(
    prices: pd.DataFrame, macro: pd.DataFrame, *, horizon: int = 1
) -> pd.DataFrame:
    """The most recent usable feature row per asset (target still unknown).

    Used to produce a genuine forward forecast: the features are fully observed
    at the asset's last trading date, while the target return would only be
    realised ``horizon`` days later. Returns the same columns as
    :func:`build_panel` (the ``target`` column is present but NaN).
    """
    cols = feature_columns()
    parts: list[pd.DataFrame] = []
    for asset in prices.columns:
        feat = _asset_frame(prices[asset], macro, horizon=horizon)
        feat = feat.dropna(subset=cols)  # keep the latest row even without a target
        if feat.empty:
            continue
        row = feat.iloc[[-1]].reset_index().rename(columns={feat.index.name or "index": "date"})
        if "date" not in row.columns:
            row = row.rename(columns={row.columns[0]: "date"})
        row.insert(1, "asset", asset)
        parts.append(row)
    if not parts:
        raise ValueError("no usable latest rows; check inputs")
    out = pd.concat(parts, ignore_index=True)
    return out.sort_values(["date", "asset"]).reset_index(drop=True)
