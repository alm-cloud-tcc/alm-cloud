"""Interpretability for the tree ensembles (SHAP, permutation importance, PDP).

In ALM it is not enough to forecast; the drivers of the forecast must be
explainable. This module fits an XGBoost model on the pooled panel and produces
three complementary views of which predictors matter:

* SHAP values (global mean absolute contribution per feature);
* permutation feature importance (degradation in fit when a feature is
  shuffled);
* partial dependence for the most influential features.

Figures are written as PNGs for direct inclusion in the dissertation.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # headless backend; no display required
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402


@dataclass(frozen=True)
class InterpretResult:
    ranking: pd.DataFrame  # feature, mean_abs_shap, permutation_importance
    sensitivity: pd.DataFrame  # feature, sensitivity_range
    figures: dict[str, Path]


def run_interpretability(
    x: np.ndarray,
    y: np.ndarray,
    feature_names: list[str],
    out_dir: Path,
    *,
    seed: int = 7,
    horizon_label: str = "",
) -> InterpretResult:
    """Fit XGBoost on the full panel and export SHAP, permutation and PDP views."""
    import shap
    from sklearn.inspection import PartialDependenceDisplay, permutation_importance
    from xgboost import XGBRegressor

    out_dir.mkdir(parents=True, exist_ok=True)
    suffix = f"_{horizon_label}" if horizon_label else ""

    model = XGBRegressor(
        n_estimators=300, max_depth=4, learning_rate=0.03,
        subsample=0.8, colsample_bytree=0.8, reg_lambda=1.0,
        random_state=seed, n_jobs=-1,
    )
    model.fit(x, y)

    # SHAP global importance.
    explainer = shap.TreeExplainer(model)
    shap_values = explainer.shap_values(x)
    mean_abs_shap = np.abs(shap_values).mean(axis=0)

    # Permutation importance (negative mean squared error scorer).
    perm = permutation_importance(
        model, x, y, n_repeats=10, random_state=seed, scoring="neg_mean_squared_error"
    )

    ranking = (
        pd.DataFrame(
            {
                "feature": feature_names,
                "mean_abs_shap": mean_abs_shap,
                "permutation_importance": perm.importances_mean,
            }
        )
        .sort_values("mean_abs_shap", ascending=False)
        .reset_index(drop=True)
    )

    figures: dict[str, Path] = {}

    # SHAP summary (bar).
    fig = plt.figure(figsize=(7, 4.5))
    order = np.argsort(mean_abs_shap)[::-1]
    plt.barh(
        [feature_names[i] for i in order][::-1],
        mean_abs_shap[order][::-1],
        color="#3b6fb0",
    )
    plt.xlabel("Contribuição média absoluta (SHAP)")
    plt.tight_layout()
    shap_path = out_dir / f"ml_shap_importancia{suffix}.png"
    fig.savefig(shap_path, dpi=150)
    plt.close(fig)
    figures["shap"] = shap_path

    # Permutation importance (bar).
    fig = plt.figure(figsize=(7, 4.5))
    perm_order = np.argsort(perm.importances_mean)[::-1]
    plt.barh(
        [feature_names[i] for i in perm_order][::-1],
        perm.importances_mean[perm_order][::-1],
        color="#b06f3b",
    )
    plt.xlabel("Importância por permutação (aumento do erro)")
    plt.tight_layout()
    perm_path = out_dir / f"ml_permutation_importancia{suffix}.png"
    fig.savefig(perm_path, dpi=150)
    plt.close(fig)
    figures["permutation"] = perm_path

    # Partial dependence for the top features.
    top = [int(i) for i in order[: min(4, len(feature_names))]]
    fig, ax = plt.subplots(figsize=(9, 6))
    PartialDependenceDisplay.from_estimator(model, x, top, feature_names=feature_names, ax=ax)
    plt.tight_layout()
    pdp_path = out_dir / f"ml_partial_dependence{suffix}.png"
    fig.savefig(pdp_path, dpi=150)
    plt.close(fig)
    figures["pdp"] = pdp_path

    # One-at-a-time sensitivity: sweep each feature from its p10 to p90 with the
    # others held at the median, and record the swing in the predicted output.
    sensitivity = _sensitivity(model, x, feature_names)
    fig = plt.figure(figsize=(7, 4.5))
    s_order = sensitivity.sort_values("sensitivity_range")
    plt.barh(s_order["feature"], s_order["sensitivity_range"], color="#3b8f6f")
    plt.xlabel("Amplitude da previsão sob variação p10–p90")
    plt.tight_layout()
    sens_path = out_dir / f"ml_sensibilidade{suffix}.png"
    fig.savefig(sens_path, dpi=150)
    plt.close(fig)
    figures["sensitivity"] = sens_path

    return InterpretResult(ranking=ranking, sensitivity=sensitivity, figures=figures)


def _sensitivity(model, x: np.ndarray, feature_names: list[str], grid: int = 25) -> pd.DataFrame:
    medians = np.median(x, axis=0)
    p10 = np.percentile(x, 10, axis=0)
    p90 = np.percentile(x, 90, axis=0)
    ranges: list[float] = []
    for j in range(x.shape[1]):
        base = np.tile(medians, (grid, 1))
        base[:, j] = np.linspace(p10[j], p90[j], grid)
        pred = model.predict(base)
        ranges.append(float(pred.max() - pred.min()))
    return (
        pd.DataFrame({"feature": feature_names, "sensitivity_range": ranges})
        .sort_values("sensitivity_range", ascending=False)
        .reset_index(drop=True)
    )
