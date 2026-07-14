"""Liability-driven (ALM-native) portfolio optimisation: surplus immunisation.

Unlike mean-variance (Markowitz), which minimises the variance of *asset*
returns in isolation, this optimiser is **liability-aware**: it reallocates the
asset budget across the portfolio's instruments so that the *saldo patrimonial*
(surplus = assets - liabilities) is as insensitive as possible to movements of
the yield curve. This is the classic immunisation / LDI objective for Defined
Benefit plans.

Model
-----
Reallocate the current total asset present value ``A`` with weights ``w`` (the
fraction of ``A`` held in each instrument), keeping the plan fully invested
(``sum(w) = 1``). Under a rate scenario ``s`` each instrument reprices by the
gross factor ``r_{i,s} = PV_i^s / PV_i^0`` and the liabilities reprice to
``L_s``. Because the asset value under ``s`` is ``A * sum_i w_i r_{i,s}`` and the
base surplus is ``A - L_0``, the surplus *change* is **linear** in ``w``:

    ΔS_s(w) = A * sum_i w_i (r_{i,s} - 1) - (L_s - L_0)

Minimising ``sum_s ΔS_s^2`` over a set of parallel and non-parallel scenarios is
therefore a convex least-squares problem, solved with SLSQP subject to the
budget constraint and per-asset concentration bounds. The scenario set spans
level (parallel) and slope (steepener/flattener) shifts, so the solution hedges
duration and, to second order, convexity and slope risk.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.optimize import minimize

from .cashflows import CashFlowSchedule
from .duration import effective_duration
from .pricing import present_value
from .yield_curve import YieldCurve

# Default optimisation scenario set (basis points). Parallel level shifts plus
# two slope shifts expressed as (short_bps, long_bps).
_DEFAULT_PARALLEL_BPS: tuple[float, ...] = (-200, -150, -100, -50, 50, 100, 150, 200)
_DEFAULT_SLOPE_BPS: tuple[tuple[float, float], ...] = ((-100, 100), (100, -100))


@dataclass(frozen=True)
class ImmunizationAsset:
    name: str
    ticker: str | None
    present_value: float
    duration: float
    current_weight: float
    optimal_weight: float

    def as_dict(self) -> dict:
        return {
            "name": self.name,
            "ticker": self.ticker,
            "present_value": self.present_value,
            "duration": self.duration,
            "current_weight": self.current_weight,
            "optimal_weight": self.optimal_weight,
        }


@dataclass(frozen=True)
class ImmunizationResult:
    assets: list[ImmunizationAsset]
    assets_pv: float
    liabilities_pv: float
    funding_ratio: float
    liabilities_duration: float
    assets_duration_before: float
    assets_duration_after: float
    duration_gap_before: float
    duration_gap_after: float
    surplus_volatility_before: float
    surplus_volatility_after: float
    success: bool
    message: str

    def as_dict(self) -> dict:
        return {
            "assets": [a.as_dict() for a in self.assets],
            "assets_pv": self.assets_pv,
            "liabilities_pv": self.liabilities_pv,
            "funding_ratio": self.funding_ratio,
            "liabilities_duration": self.liabilities_duration,
            "assets_duration_before": self.assets_duration_before,
            "assets_duration_after": self.assets_duration_after,
            "duration_gap_before": self.duration_gap_before,
            "duration_gap_after": self.duration_gap_after,
            "surplus_volatility_before": self.surplus_volatility_before,
            "surplus_volatility_after": self.surplus_volatility_after,
            "success": self.success,
            "message": self.message,
        }


def _scenario_curves(
    curve: YieldCurve,
    parallel_bps: tuple[float, ...],
    slope_bps: tuple[tuple[float, float], ...],
) -> list[YieldCurve]:
    curves = [curve.parallel_shift(bps / 10_000.0) for bps in parallel_bps]
    curves += [curve.slope_shift(s / 10_000.0, l / 10_000.0) for s, l in slope_bps]
    return curves


def _duration_gap(assets_dur: float, liab_dur: float, a_pv: float, l_pv: float) -> float:
    """Normalised duration gap, consistent with ``BalanceMetrics.duration_gap``."""
    if a_pv == 0:
        return 0.0
    return assets_dur - (l_pv / a_pv) * liab_dur


def immunize_surplus(
    asset_schedules: list[CashFlowSchedule],
    asset_names: list[str],
    liabilities: CashFlowSchedule,
    curve: YieldCurve,
    asset_tickers: list[str | None] | None = None,
    max_weight: float = 1.0,
    parallel_bps: tuple[float, ...] = _DEFAULT_PARALLEL_BPS,
    slope_bps: tuple[tuple[float, float], ...] = _DEFAULT_SLOPE_BPS,
    bump: float = 0.0001,
) -> ImmunizationResult:
    """Reallocate assets to minimise surplus volatility under curve shifts."""
    if len(asset_schedules) != len(asset_names):
        raise ValueError("asset_schedules and asset_names must have the same length.")
    tickers = asset_tickers or [None] * len(asset_schedules)

    # Keep only instruments that carry present value (droppable: zero/near-zero PV).
    base_pvs = [present_value(s, curve) for s in asset_schedules]
    kept = [i for i, pv in enumerate(base_pvs) if pv > 1e-6]
    if len(kept) < 2:
        raise ValueError(
            "A imunização requer ao menos 2 ativos com valor presente positivo na carteira."
        )

    schedules = [asset_schedules[i] for i in kept]
    names = [asset_names[i] for i in kept]
    tick = [tickers[i] for i in kept]
    pvs = np.array([base_pvs[i] for i in kept], dtype=float)

    n = len(schedules)
    a_total = float(pvs.sum())
    l_pv = present_value(liabilities, curve)
    current_w = pvs / a_total

    if max_weight * n < 1.0 - 1e-9:
        raise ValueError(
            f"Limite por ativo ({max_weight:.0%}) é baixo demais para {n} ativos "
            "(a soma dos limites não alcança 100%)."
        )

    # Per-instrument effective duration (equities at t=0 have ~0 duration).
    durations = np.array([effective_duration(s, curve, bump) for s in schedules], dtype=float)
    liab_dur = effective_duration(liabilities, curve, bump)

    # Build the linear system ΔS_s(w) = a_total * (a_s · w) - b_s over the scenario
    # set, but normalise by the asset budget so residuals are O(1) (raw R$^2
    # objectives are ~1e12 and break SLSQP's line search). Scaling the objective
    # by a positive constant leaves the argmin unchanged; volatility is rescaled
    # back to R$ for reporting.
    curves = _scenario_curves(curve, parallel_bps, slope_bps)
    rows: list[np.ndarray] = []
    b: list[float] = []
    for shifted in curves:
        asset_factors = np.array(
            [present_value(s, shifted) / pv for s, pv in zip(schedules, pvs)], dtype=float
        )
        l_s = present_value(liabilities, shifted)
        rows.append(asset_factors - 1.0)
        b.append((l_s - l_pv) / a_total)
    matrix = np.vstack(rows)
    b_vec = np.array(b, dtype=float)

    def objective(w: np.ndarray) -> float:
        resid = matrix @ w - b_vec
        return float(resid @ resid)

    def gradient(w: np.ndarray) -> np.ndarray:
        resid = matrix @ w - b_vec
        return 2.0 * (matrix.T @ resid)

    bounds = [(0.0, float(max_weight)) for _ in range(n)]
    constraints = [{"type": "eq", "fun": lambda w: float(np.sum(w) - 1.0)}]
    # Uniform start is always feasible: the concentration guard above ensures
    # 1/n <= max_weight, and it sums to 1 (current weights may breach the cap).
    x0 = np.full(n, 1.0 / n)

    res = minimize(
        objective,
        x0,
        jac=gradient,
        method="SLSQP",
        bounds=bounds,
        constraints=constraints,
        options={"ftol": 1e-12, "maxiter": 1000},
    )
    optimal_w = np.clip(res.x, 0.0, max_weight)
    if optimal_w.sum() > 0:
        optimal_w = optimal_w / optimal_w.sum()

    def surplus_vol(w: np.ndarray) -> float:
        # Residuals are normalised by a_total; rescale to R$ for reporting.
        resid = a_total * (matrix @ w - b_vec)
        return float(np.sqrt(np.mean(resid**2)))

    assets_dur_before = float(current_w @ durations)
    assets_dur_after = float(optimal_w @ durations)

    assets = [
        ImmunizationAsset(
            name=names[i],
            ticker=tick[i],
            present_value=float(pvs[i]),
            duration=float(durations[i]),
            current_weight=float(current_w[i]),
            optimal_weight=float(optimal_w[i]),
        )
        for i in range(n)
    ]

    return ImmunizationResult(
        assets=assets,
        assets_pv=a_total,
        liabilities_pv=l_pv,
        funding_ratio=(a_total / l_pv) if l_pv != 0 else float("inf"),
        liabilities_duration=liab_dur,
        assets_duration_before=assets_dur_before,
        assets_duration_after=assets_dur_after,
        duration_gap_before=_duration_gap(assets_dur_before, liab_dur, a_total, l_pv),
        duration_gap_after=_duration_gap(assets_dur_after, liab_dur, a_total, l_pv),
        surplus_volatility_before=surplus_vol(current_w),
        surplus_volatility_after=surplus_vol(optimal_w),
        success=bool(res.success),
        message=str(res.message),
    )
