"""Markowitz mean-variance portfolio optimisation.

Two solvers are provided:

* :func:`min_variance_analytical` -- closed-form Lagrangian solution for the
  budget + target-return problem (no inequality constraints). It serves as the
  *independent reference* in the numerical test battery.
* :func:`optimize_min_variance` -- numerical solver (``scipy.optimize`` SLSQP)
  supporting regulatory box constraints (per-asset lower/upper bounds), a
  long-only default and an optional target return.

Both minimise portfolio variance ``w' Σ w`` subject to ``sum(w) = 1`` and,
optionally, ``w' μ = target_return``.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.optimize import minimize


@dataclass(frozen=True)
class OptimizationResult:
    weights: list[float]
    expected_return: float
    variance: float
    volatility: float
    success: bool
    message: str

    def as_dict(self) -> dict:
        return {
            "weights": self.weights,
            "expected_return": self.expected_return,
            "variance": self.variance,
            "volatility": self.volatility,
            "success": self.success,
            "message": self.message,
        }


def _validate(cov: np.ndarray, mu: np.ndarray | None) -> None:
    if cov.ndim != 2 or cov.shape[0] != cov.shape[1]:
        raise ValueError("Covariance matrix must be square.")
    if not np.allclose(cov, cov.T, atol=1e-10):
        raise ValueError("Covariance matrix must be symmetric.")
    if mu is not None and mu.shape[0] != cov.shape[0]:
        raise ValueError("Expected-return vector and covariance matrix dimensions differ.")


def min_variance_analytical(cov, mu, target_return: float) -> np.ndarray:
    """Closed-form min-variance weights for a target return (no box bounds).

    Solves ``min w'Σw`` s.t. ``w'1 = 1`` and ``w'μ = target`` via Lagrange
    multipliers. Used as the independent reference solution.
    """
    cov = np.asarray(cov, dtype=float)
    mu = np.asarray(mu, dtype=float)
    _validate(cov, mu)
    inv = np.linalg.inv(cov)
    ones = np.ones(len(mu))
    a = ones @ inv @ ones
    b = ones @ inv @ mu
    c = mu @ inv @ mu
    d = a * c - b * b
    if abs(d) < 1e-18:
        raise ValueError("Degenerate problem (returns are collinear).")
    lam = (c - b * target_return) / d
    gam = (a * target_return - b) / d
    return inv @ (lam * ones + gam * mu)


def global_min_variance_analytical(cov) -> np.ndarray:
    """Closed-form global minimum-variance portfolio (budget constraint only)."""
    cov = np.asarray(cov, dtype=float)
    _validate(cov, None)
    inv = np.linalg.inv(cov)
    ones = np.ones(cov.shape[0])
    w = inv @ ones
    return w / (ones @ w)


def optimize_min_variance(
    cov,
    mu=None,
    target_return: float | None = None,
    lower_bounds=None,
    upper_bounds=None,
    long_only: bool = True,
) -> OptimizationResult:
    """Numerically minimise variance subject to budget, target and box bounds.

    Parameters
    ----------
    cov:
        Covariance matrix (n x n).
    mu:
        Expected returns (n,). Required if ``target_return`` is given.
    target_return:
        If provided, adds the equality constraint ``w'μ = target_return``.
    lower_bounds, upper_bounds:
        Per-asset regulatory box constraints (decimals). Defaults: ``0`` lower
        when ``long_only`` else ``None``; ``1`` upper.
    """
    cov = np.asarray(cov, dtype=float)
    n = cov.shape[0]
    mu_arr = np.asarray(mu, dtype=float) if mu is not None else None
    _validate(cov, mu_arr)
    if target_return is not None and mu_arr is None:
        raise ValueError("target_return requires expected returns (mu).")

    lo = np.zeros(n) if long_only else np.full(n, -np.inf)
    if lower_bounds is not None:
        lo = np.asarray(lower_bounds, dtype=float)
    hi = np.ones(n)
    if upper_bounds is not None:
        hi = np.asarray(upper_bounds, dtype=float)
    bounds = [(float(lower), float(upper)) for lower, upper in zip(lo, hi)]

    constraints = [{"type": "eq", "fun": lambda w: np.sum(w) - 1.0}]
    if target_return is not None:
        constraints.append(
            {"type": "eq", "fun": lambda w, m=mu_arr, t=target_return: float(w @ m - t)}
        )

    def objective(w: np.ndarray) -> float:
        return float(w @ cov @ w)

    x0 = np.full(n, 1.0 / n)
    res = minimize(
        objective,
        x0,
        method="SLSQP",
        bounds=bounds,
        constraints=constraints,
        options={"ftol": 1e-12, "maxiter": 1000},
    )
    w = res.x
    variance = float(w @ cov @ w)
    exp_ret = float(w @ mu_arr) if mu_arr is not None else float("nan")
    return OptimizationResult(
        weights=[float(x) for x in w],
        expected_return=exp_ret,
        variance=variance,
        volatility=float(np.sqrt(max(variance, 0.0))),
        success=bool(res.success),
        message=str(res.message),
    )


def efficient_frontier(cov, mu, n_points: int = 20, **kwargs) -> list[OptimizationResult]:
    """Sample the efficient frontier between min and max feasible returns."""
    mu_arr = np.asarray(mu, dtype=float)
    targets = np.linspace(mu_arr.min(), mu_arr.max(), n_points)
    return [optimize_min_variance(cov, mu, float(t), **kwargs) for t in targets]
