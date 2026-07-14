"""Feature selection for the forecasting panel.

Ranks the engineered predictors with three complementary criteria and selects
those a tree ensemble considers above-average. This makes the "seleção de
atributos" step explicit and reproducible, and its output feeds both the
methodology (how features are chosen) and the discussion (which predictors
survive).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class SelectionResult:
    ranking: pd.DataFrame  # feature, rf_importance, f_score, mutual_info, selected
    selected: list[str]


def select_features(
    x: np.ndarray, y: np.ndarray, feature_names: list[str], *, seed: int = 7
) -> SelectionResult:
    """Score features by ANOVA F, mutual information and Random Forest importance.

    A feature is selected when its Random Forest importance is at least the mean
    importance, a standard embedded-selection threshold. The other two scores are
    reported alongside so the selection can be read from more than one angle.
    """
    from sklearn.ensemble import RandomForestRegressor
    from sklearn.feature_selection import f_regression, mutual_info_regression

    f_scores, _ = f_regression(x, y)
    mutual = mutual_info_regression(x, y, random_state=seed)

    forest = RandomForestRegressor(
        n_estimators=300, max_depth=6, min_samples_leaf=20, random_state=seed, n_jobs=-1
    )
    forest.fit(x, y)
    importances = forest.feature_importances_
    threshold = float(importances.mean())

    ranking = (
        pd.DataFrame(
            {
                "feature": feature_names,
                "rf_importance": importances,
                "f_score": f_scores,
                "mutual_info": mutual,
                "selected": importances >= threshold,
            }
        )
        .sort_values("rf_importance", ascending=False)
        .reset_index(drop=True)
    )
    selected = ranking.loc[ranking["selected"], "feature"].tolist()
    return SelectionResult(ranking=ranking, selected=selected)
