"""Numerical checks for the forecasting metrics against closed-form references."""

from __future__ import annotations

import math

import numpy as np
import pytest

from alm.research.forecasting import metrics

pytestmark = pytest.mark.numerical


def test_perfect_prediction() -> None:
    y = np.array([0.01, -0.02, 0.03, 0.00])
    m = metrics.compute_all(y, y.copy())
    assert m.rmse == pytest.approx(0.0)
    assert m.mae == pytest.approx(0.0)
    assert m.r2 == pytest.approx(1.0)
    assert m.mape_price == pytest.approx(0.0)


def test_rmse_and_mae_known_values() -> None:
    y_true = np.array([0.0, 0.0])
    y_pred = np.array([1.0, -1.0])
    assert metrics.rmse(y_true, y_pred) == pytest.approx(1.0)
    assert metrics.mae(y_true, y_pred) == pytest.approx(1.0)


def test_r2_zero_for_mean_predictor() -> None:
    y_true = np.array([1.0, 2.0, 3.0, 4.0])
    y_pred = np.full_like(y_true, y_true.mean())
    assert metrics.r2_score(y_true, y_pred) == pytest.approx(0.0)


def test_r2_can_be_negative() -> None:
    y_true = np.array([1.0, 2.0, 3.0])
    y_pred = np.array([3.0, 2.0, 1.0])  # worse than the mean
    assert metrics.r2_score(y_true, y_pred) < 0.0


def test_mape_price_closed_form() -> None:
    # A log-return error of ln(2) maps to a 100% relative price error.
    y_true = np.array([0.0])
    y_pred = np.array([math.log(2.0)])
    assert metrics.mape_price(y_true, y_pred) == pytest.approx(100.0)


def test_directional_accuracy() -> None:
    y_true = np.array([0.02, -0.01, 0.03, -0.04])
    y_pred = np.array([0.01, -0.02, -0.01, -0.05])  # 3rd sign wrong
    assert metrics.directional_accuracy(y_true, y_pred) == pytest.approx(0.75)


def test_directional_accuracy_excludes_flat_actuals() -> None:
    y_true = np.array([0.0, 0.0, 0.01])
    y_pred = np.array([0.5, -0.5, 0.2])
    # only the last observation has a direction; predicted sign matches.
    assert metrics.directional_accuracy(y_true, y_pred) == pytest.approx(1.0)


def test_diebold_mariano_prefers_better_model() -> None:
    rng = np.random.default_rng(7)
    y_true = rng.normal(scale=0.02, size=400)
    good = y_true + rng.normal(scale=0.005, size=400)
    bad = y_true + rng.normal(scale=0.05, size=400)
    stat, p = metrics.diebold_mariano(y_true, good, bad)
    assert stat < 0  # model A (good) has the smaller loss
    assert 0.0 <= p <= 1.0
