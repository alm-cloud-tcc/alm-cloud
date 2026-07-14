"""Temporal validation splits (walk-forward with an embargo).

The panel is ordered by trading date. Validation never shuffles: each fold
trains on an expanding window of the earliest dates and tests on the block of
dates that immediately follows. An embargo of ``horizon`` trading days is left
between the last training date and the first test date, so that a training
target (a forward return realised ``horizon`` days later) never overlaps the
test period. This is a purged, embargoed walk-forward, appropriate for
overlapping-horizon targets.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Fold:
    """One walk-forward fold, expressed over the ordered unique dates."""

    index: int
    train_dates: np.ndarray  # sorted unique dates used for training
    test_dates: np.ndarray  # sorted unique dates used for testing


def walk_forward_folds(
    unique_dates: np.ndarray,
    *,
    n_folds: int = 5,
    horizon: int = 1,
    min_train_frac: float = 0.4,
) -> list[Fold]:
    """Build expanding-window folds over sorted unique trading dates.

    ``min_train_frac`` of the dates seeds the first training window; the
    remaining dates are divided into ``n_folds`` contiguous test blocks. The
    ``horizon`` most recent training dates before each test block are embargoed
    (dropped from training) to avoid target overlap.
    """
    dates = np.asarray(sorted(np.unique(unique_dates)))
    total = dates.size
    if total < n_folds + 2:
        raise ValueError(f"not enough dates ({total}) for {n_folds} folds")
    if not 0.0 < min_train_frac < 1.0:
        raise ValueError("min_train_frac must be in (0, 1)")

    seed = int(round(total * min_train_frac))
    seed = max(seed, horizon + 1)
    remaining = total - seed
    if remaining < n_folds:
        raise ValueError("not enough dates left after the initial training window")

    block = remaining // n_folds
    folds: list[Fold] = []
    for k in range(n_folds):
        test_start = seed + k * block
        test_end = total if k == n_folds - 1 else seed + (k + 1) * block
        train_end = max(test_start - horizon, 1)  # embargo of `horizon` dates
        train_dates = dates[:train_end]
        test_dates = dates[test_start:test_end]
        if train_dates.size == 0 or test_dates.size == 0:
            continue
        folds.append(Fold(index=k, train_dates=train_dates, test_dates=test_dates))
    return folds
