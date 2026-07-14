"""Model registry for the comparative forecasting study.

Two families of models share a single evaluation protocol through
:class:`FoldContext`:

* Feature-based models (naive baseline, linear regression, Random Forest,
  XGBoost, MLP) read the engineered feature matrix.
* Series-based models (ARIMA per asset, VAR across assets) read the daily
  log-return series and forecast the forward return by summing the next
  ``horizon`` daily forecasts.

The LSTM is a feature-sequence model that runs in a separate process
(:mod:`alm.research.forecasting.lstm_runner`) because torch and xgboost cannot
share one process on this platform (duplicate OpenMP runtimes segfault).

Every model exposes ``predict_fold(ctx) -> np.ndarray`` returning predictions
aligned to the order of ``ctx.test_pairs`` / ``ctx.X_test``.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class FoldContext:
    """Everything a model needs to fit on one fold and predict its test rows."""

    horizon: int
    feature_names: list[str]
    x_train: np.ndarray
    y_train: np.ndarray
    x_test: np.ndarray
    test_pairs: pd.DataFrame  # columns: date, asset; row order matches x_test
    returns: pd.DataFrame  # daily log returns; index date, columns asset (full history)
    train_dates: np.ndarray
    test_dates: np.ndarray
    seed: int


@dataclass(frozen=True)
class Prediction:
    """A model's fold predictions with separated training and inference cost."""

    values: np.ndarray
    train_seconds: float
    infer_seconds: float


# --------------------------------------------------------------------------- #
# Feature-based models
# --------------------------------------------------------------------------- #
class _Model:
    name = "abstract"
    needs_scaling = False

    def predict_fold(self, ctx: FoldContext) -> Prediction:  # pragma: no cover
        raise NotImplementedError

    @staticmethod
    def _standardize(x_train: np.ndarray, x_test: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        mean = x_train.mean(axis=0)
        std = x_train.std(axis=0)
        std[std == 0] = 1.0
        return (x_train - mean) / std, (x_test - mean) / std


class NaiveModel(_Model):
    """Random-walk baseline: the expected forward log return is zero."""

    name = "Ingênuo (passeio aleatório)"

    def predict_fold(self, ctx: FoldContext) -> Prediction:
        start = time.perf_counter()
        values = np.zeros(ctx.x_test.shape[0], dtype=float)
        return Prediction(values=values, train_seconds=0.0, infer_seconds=time.perf_counter() - start)


class _SklearnModel(_Model):
    """Feature-based model with timed fit (train) and predict (inference)."""

    def _make(self, ctx: FoldContext):  # pragma: no cover - overridden
        raise NotImplementedError

    def predict_fold(self, ctx: FoldContext) -> Prediction:
        if self.needs_scaling:
            xtr, xte = self._standardize(ctx.x_train, ctx.x_test)
        else:
            xtr, xte = ctx.x_train, ctx.x_test
        model = self._make(ctx)
        t0 = time.perf_counter()
        model.fit(xtr, ctx.y_train)
        train_seconds = time.perf_counter() - t0
        t1 = time.perf_counter()
        values = model.predict(xte)
        return Prediction(values=values, train_seconds=train_seconds, infer_seconds=time.perf_counter() - t1)


class LinearModel(_SklearnModel):
    name = "Regressão Linear"
    needs_scaling = True

    def _make(self, ctx: FoldContext):
        from sklearn.linear_model import LinearRegression

        return LinearRegression()


class RandomForestModel(_SklearnModel):
    name = "Random Forest"

    def _make(self, ctx: FoldContext):
        from sklearn.ensemble import RandomForestRegressor

        return RandomForestRegressor(
            n_estimators=300, max_depth=6, min_samples_leaf=20,
            random_state=ctx.seed, n_jobs=-1,
        )


class XGBoostModel(_SklearnModel):
    name = "XGBoost"

    def _make(self, ctx: FoldContext):
        from xgboost import XGBRegressor

        return XGBRegressor(
            n_estimators=300, max_depth=4, learning_rate=0.03,
            subsample=0.8, colsample_bytree=0.8, reg_lambda=1.0,
            random_state=ctx.seed, n_jobs=-1,
        )


class MLPModel(_SklearnModel):
    name = "Rede Neural (MLP)"
    needs_scaling = True

    def _make(self, ctx: FoldContext):
        from sklearn.neural_network import MLPRegressor

        return MLPRegressor(
            hidden_layer_sizes=(32, 16), activation="relu", alpha=1e-3,
            max_iter=500, random_state=ctx.seed,
        )


# --------------------------------------------------------------------------- #
# Series-based models
# --------------------------------------------------------------------------- #
class ARIMAModel(_Model):
    """Per-asset ARIMA(1,0,1) on daily returns; forward return is the sum of the
    next ``horizon`` one-day forecasts from each origin date."""

    name = "ARIMA"

    def predict_fold(self, ctx: FoldContext) -> Prediction:
        from statsmodels.tsa.arima.model import ARIMA

        preds: dict[tuple[pd.Timestamp, str], float] = {}
        train_seconds = 0.0
        infer_seconds = 0.0
        train_end = pd.Timestamp(ctx.train_dates[-1])
        test_set = {pd.Timestamp(d) for d in ctx.test_dates}
        for asset in ctx.returns.columns:
            series = ctx.returns[asset].dropna()
            train = series.loc[series.index <= train_end]
            if train.shape[0] < 30:
                continue
            try:
                t0 = time.perf_counter()
                res = ARIMA(train.values, order=(1, 0, 1), trend="c").fit()
                train_seconds += time.perf_counter() - t0
            except Exception:
                continue
            # Roll through the post-training dates with an incremental Kalman
            # append (O(1) per step); forecast h days from each test origin.
            last_test = max(test_set)
            post = series.loc[(series.index > train_end) & (series.index <= last_test)]
            for origin, value in post.items():
                try:
                    t1 = time.perf_counter()
                    res = res.append([float(value)], refit=False)
                    infer_seconds += time.perf_counter() - t1
                except Exception:
                    break
                if origin in test_set:
                    try:
                        t2 = time.perf_counter()
                        forecast = res.forecast(steps=ctx.horizon)
                        infer_seconds += time.perf_counter() - t2
                    except Exception:
                        continue
                    preds[(pd.Timestamp(origin), asset)] = float(np.sum(forecast))
        return Prediction(
            values=self._align(ctx, preds),
            train_seconds=train_seconds,
            infer_seconds=infer_seconds,
        )

    @staticmethod
    def _align(ctx: FoldContext, preds: dict) -> np.ndarray:
        out = np.zeros(ctx.test_pairs.shape[0], dtype=float)
        for i, (_, row) in enumerate(ctx.test_pairs.iterrows()):
            out[i] = preds.get((pd.Timestamp(row["date"]), row["asset"]), 0.0)
        return out


class VARModel(_Model):
    """Multivariate VAR across assets; forward return per asset is the sum of the
    next ``horizon`` forecast daily returns from each origin date."""

    name = "VAR"

    def predict_fold(self, ctx: FoldContext) -> Prediction:
        from statsmodels.tsa.api import VAR

        empty = np.zeros(ctx.test_pairs.shape[0], dtype=float)
        aligned = ctx.returns.dropna()
        train_end = pd.Timestamp(ctx.train_dates[-1])
        train = aligned.loc[aligned.index <= train_end]
        if train.shape[0] < 40 or train.shape[1] < 2:
            return Prediction(values=empty, train_seconds=0.0, infer_seconds=0.0)
        try:
            t0 = time.perf_counter()
            res = VAR(train.values).fit(maxlags=1)
            train_seconds = time.perf_counter() - t0
        except Exception:
            return Prediction(values=empty, train_seconds=0.0, infer_seconds=0.0)
        lag = max(res.k_ar, 1)
        assets = list(aligned.columns)
        test_set = {pd.Timestamp(d) for d in ctx.test_dates}
        preds: dict[tuple[pd.Timestamp, str], float] = {}
        infer_seconds = 0.0
        for origin in aligned.index:
            if origin <= train_end or origin not in test_set:
                continue
            history = aligned.loc[aligned.index <= origin].values
            if history.shape[0] < lag:
                continue
            try:
                t1 = time.perf_counter()
                forecast = res.forecast(history[-lag:], steps=ctx.horizon)
                infer_seconds += time.perf_counter() - t1
            except Exception:
                continue
            summed = forecast.sum(axis=0)
            for j, asset in enumerate(assets):
                preds[(origin, asset)] = float(summed[j])
        return Prediction(
            values=ARIMAModel._align(ctx, preds),
            train_seconds=train_seconds,
            infer_seconds=infer_seconds,
        )


# --------------------------------------------------------------------------- #
# LSTM (isolated subprocess)
# --------------------------------------------------------------------------- #
class LSTMModel(_Model):
    """Sequence model trained by a separate torch process.

    The features and targets are handed to :mod:`lstm_runner` through a
    temporary ``.npz`` file; predictions come back through a ``.npy`` file. The
    parent process never imports torch, which avoids the OpenMP clash with
    xgboost.
    """

    name = "LSTM"

    @staticmethod
    def available() -> bool:
        try:
            import importlib.util

            return importlib.util.find_spec("torch") is not None
        except Exception:  # pragma: no cover
            return False

    def predict_fold(self, ctx: FoldContext) -> Prediction:
        xtr, xte = self._standardize(ctx.x_train, ctx.x_test)
        with tempfile.TemporaryDirectory() as tmp:
            in_path = Path(tmp) / "in.npz"
            out_path = Path(tmp) / "out.npz"
            np.savez(
                in_path,
                x_train=xtr,
                y_train=ctx.y_train,
                x_test=xte,
                feature_names=np.array(ctx.feature_names, dtype=object),
            )
            cmd = [
                sys.executable, "-m", "alm.research.forecasting.lstm_runner",
                "--input", str(in_path), "--output", str(out_path),
                "--seed", str(ctx.seed),
            ]
            proc = subprocess.run(cmd, capture_output=True, text=True)
            if proc.returncode != 0 or not out_path.exists():
                raise RuntimeError(f"lstm_runner falhou: {proc.stderr[-500:]}")
            data = np.load(out_path)
            return Prediction(
                values=data["preds"],
                train_seconds=float(data["train_seconds"]),
                infer_seconds=float(data["infer_seconds"]),
            )


# --------------------------------------------------------------------------- #
# Registry
# --------------------------------------------------------------------------- #
def default_models(include_lstm: bool = True) -> list[_Model]:
    """The models compared in the study, in reporting order."""
    models: list[_Model] = [
        NaiveModel(),
        LinearModel(),
        ARIMAModel(),
        VARModel(),
        RandomForestModel(),
        XGBoostModel(),
        MLPModel(),
    ]
    if include_lstm and LSTMModel.available():
        models.append(LSTMModel())
    return models


def tree_models() -> dict[str, _Model]:
    """Models eligible for SHAP/PDP interpretability (tree ensembles)."""
    return {"Random Forest": RandomForestModel(), "XGBoost": XGBoostModel()}
