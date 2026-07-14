"""Numerical tests for Markowitz optimisation.

The SLSQP solver is validated against an independent closed-form Lagrangian
reference. The variance must differ by no more than a small tolerance from the
reference solver; here we use a strict 0.5%.
"""

from __future__ import annotations

import numpy as np
import pytest

from alm.domain.finance.optimization import (
    global_min_variance_analytical,
    min_variance_analytical,
    optimize_min_variance,
)

pytestmark = pytest.mark.numerical

COV = np.array(
    [
        [0.0400, 0.0060, 0.0020],
        [0.0060, 0.0225, 0.0010],
        [0.0020, 0.0010, 0.0100],
    ]
)
MU = np.array([0.12, 0.10, 0.07])

# Tolerance for variance vs reference solver.
VARIANCE_TOLERANCE_PCT = 0.5


def test_target_return_matches_analytical_reference():
    target = 0.10
    ref_w = min_variance_analytical(COV, MU, target)
    result = optimize_min_variance(
        COV, mu=MU, target_return=target, lower_bounds=[-1, -1, -1], upper_bounds=[2, 2, 2]
    )
    ref_var = float(ref_w @ COV @ ref_w)
    rel_diff_pct = abs(result.variance - ref_var) / ref_var * 100
    assert rel_diff_pct < VARIANCE_TOLERANCE_PCT
    assert result.weights == pytest.approx(list(ref_w), abs=1e-3)


def test_weights_sum_to_one():
    result = optimize_min_variance(COV, mu=MU, target_return=0.09)
    assert sum(result.weights) == pytest.approx(1.0, abs=1e-6)


def test_target_return_is_attained():
    result = optimize_min_variance(
        COV, mu=MU, target_return=0.095, lower_bounds=[-1, -1, -1], upper_bounds=[2, 2, 2]
    )
    assert result.expected_return == pytest.approx(0.095, abs=1e-4)


def test_global_min_variance_reference():
    ref = global_min_variance_analytical(COV)
    result = optimize_min_variance(COV, long_only=False, lower_bounds=[-1, -1, -1])
    assert result.weights == pytest.approx(list(ref), abs=1e-3)


def test_long_only_respects_bounds():
    result = optimize_min_variance(COV, mu=MU, target_return=0.11, long_only=True)
    assert all(w >= -1e-6 for w in result.weights)
    assert sum(result.weights) == pytest.approx(1.0, abs=1e-6)


def test_regulatory_upper_bound_enforced():
    # Cap each asset at 50% (regulatory concentration limit caricature).
    result = optimize_min_variance(
        COV, mu=MU, target_return=0.10, upper_bounds=[0.5, 0.5, 0.5]
    )
    assert all(w <= 0.5 + 1e-6 for w in result.weights)


def test_non_square_covariance_raises():
    with pytest.raises(ValueError):
        optimize_min_variance(np.array([[1.0, 0.0]]))


def test_minimum_variance_not_above_equal_weight():
    eq = np.array([1 / 3, 1 / 3, 1 / 3])
    eq_var = float(eq @ COV @ eq)
    gmv = optimize_min_variance(COV, long_only=False, lower_bounds=[-1, -1, -1])
    assert gmv.variance <= eq_var + 1e-9
