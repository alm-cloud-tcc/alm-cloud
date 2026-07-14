"""Checks that the walk-forward splits are temporal and embargoed."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from alm.research.forecasting.splits import walk_forward_folds

pytestmark = pytest.mark.numerical


def _dates(n: int) -> np.ndarray:
    return np.array(pd.bdate_range("2015-01-01", periods=n).values)


def test_number_of_folds() -> None:
    folds = walk_forward_folds(_dates(300), n_folds=5, horizon=1)
    assert len(folds) == 5


def test_train_strictly_precedes_test_with_embargo() -> None:
    dates = _dates(300)
    horizon = 5
    folds = walk_forward_folds(dates, n_folds=5, horizon=horizon)
    pos = {d: i for i, d in enumerate(sorted(dates))}
    for fold in folds:
        last_train = max(pos[d] for d in fold.train_dates)
        first_test = min(pos[d] for d in fold.test_dates)
        # every training date is before every test date
        assert last_train < first_test
        # at least `horizon` dates are embargoed between train and test
        assert first_test - last_train >= horizon


def test_test_blocks_do_not_overlap() -> None:
    folds = walk_forward_folds(_dates(300), n_folds=5, horizon=1)
    seen: set = set()
    for fold in folds:
        block = set(fold.test_dates.tolist())
        assert not (block & seen)
        seen |= block


def test_training_window_expands() -> None:
    folds = walk_forward_folds(_dates(300), n_folds=5, horizon=1)
    sizes = [f.train_dates.size for f in folds]
    assert sizes == sorted(sizes)  # non-decreasing (expanding window)


def test_raises_when_too_few_dates() -> None:
    with pytest.raises(ValueError):
        walk_forward_folds(_dates(4), n_folds=5, horizon=1)
