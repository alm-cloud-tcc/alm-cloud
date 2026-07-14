"""Forecast-accuracy metrics for the comparative study.

The prediction target is the forward log return of an asset. Accuracy is
therefore measured on returns (RMSE, MAE, R2). The mean absolute percentage
error is reported on the reconstructed price level rather than on the return,
because the return crosses zero and a percentage error on it is undefined or
explodes. With a common base price ``P_t`` the reconstructed relative price
error reduces to ``|exp(y_pred - y_true) - 1|``, which is what
:func:`mape_price` computes.

Out-of-sample R2 may be negative when a model predicts returns worse than a
constant equal to the test mean. That is an expected outcome for return series,
not an implementation error.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class ForecastMetrics:
    """Accuracy and cost of a single model at a single horizon."""

    rmse: float
    mae: float
    r2: float
    mape_price: float
    directional_accuracy: float
    n: int

    def as_dict(self) -> dict:
        return {
            "rmse": self.rmse,
            "mae": self.mae,
            "r2": self.r2,
            "mape_price": self.mape_price,
            "directional_accuracy": self.directional_accuracy,
            "n": self.n,
        }


def _validate(y_true: np.ndarray, y_pred: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    y_true = np.asarray(y_true, dtype=float).ravel()
    y_pred = np.asarray(y_pred, dtype=float).ravel()
    if y_true.shape != y_pred.shape:
        raise ValueError(f"y_true and y_pred must match: {y_true.shape} vs {y_pred.shape}")
    if y_true.size == 0:
        raise ValueError("empty arrays")
    mask = np.isfinite(y_true) & np.isfinite(y_pred)
    return y_true[mask], y_pred[mask]


def rmse(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    yt, yp = _validate(y_true, y_pred)
    return float(np.sqrt(np.mean((yt - yp) ** 2)))


def mae(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    yt, yp = _validate(y_true, y_pred)
    return float(np.mean(np.abs(yt - yp)))


def r2_score(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """Coefficient of determination against the mean of ``y_true``."""
    yt, yp = _validate(y_true, y_pred)
    ss_res = float(np.sum((yt - yp) ** 2))
    ss_tot = float(np.sum((yt - np.mean(yt)) ** 2))
    if ss_tot == 0.0:
        return float("nan")
    return 1.0 - ss_res / ss_tot


def mape_price(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """MAPE on the reconstructed price level, expressed as a percentage.

    Predicted and actual returns share the base price ``P_t`` at the moment of
    forecast, so ``|P_hat - P| / P = |exp(y_pred - y_true) - 1|``.
    """
    yt, yp = _validate(y_true, y_pred)
    return float(np.mean(np.abs(np.expm1(yp - yt))) * 100.0)


def directional_accuracy(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """Fraction of observations whose predicted return sign matches the actual.

    Observations with a flat actual return (sign zero) are excluded from the
    denominator, since there is no direction to predict.
    """
    yt, yp = _validate(y_true, y_pred)
    nonflat = np.sign(yt) != 0
    if not np.any(nonflat):
        return float("nan")
    return float(np.mean(np.sign(yp[nonflat]) == np.sign(yt[nonflat])))


def compute_all(y_true: np.ndarray, y_pred: np.ndarray) -> ForecastMetrics:
    yt, yp = _validate(y_true, y_pred)
    return ForecastMetrics(
        rmse=rmse(yt, yp),
        mae=mae(yt, yp),
        r2=r2_score(yt, yp),
        mape_price=mape_price(yt, yp),
        directional_accuracy=directional_accuracy(yt, yp),
        n=int(yt.size),
    )


def diebold_mariano(
    y_true: np.ndarray, pred_a: np.ndarray, pred_b: np.ndarray, *, power: int = 2
) -> tuple[float, float]:
    """Diebold-Mariano test comparing the accuracy of two forecasts.

    Returns ``(statistic, p_value)`` under the null of equal predictive
    accuracy. A negative statistic favours model A (smaller loss). The loss is
    the squared error by default. The long-run variance uses a simple
    Newey-West-free estimate adequate for the one-step loss differential; for
    multi-step forecasts this is an approximation.
    """
    from scipy import stats  # local import to keep module import cheap

    yt, pa = _validate(y_true, pred_a)
    _, pb = _validate(y_true, pred_b)
    loss_a = np.abs(yt - pa) ** power
    loss_b = np.abs(yt - pb) ** power
    d = loss_a - loss_b
    n = d.size
    mean_d = float(np.mean(d))
    var_d = float(np.var(d, ddof=1))
    if var_d == 0.0 or n < 2:
        return float("nan"), float("nan")
    stat = mean_d / np.sqrt(var_d / n)
    p_value = 2.0 * (1.0 - stats.t.cdf(abs(stat), df=n - 1))
    return float(stat), float(p_value)
