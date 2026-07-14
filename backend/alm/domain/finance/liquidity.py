"""Liquidity ladder: projected asset inflows versus liability outflows.

The ladder buckets the asset and liability cash flows into calendar periods and,
for each period, reports the projected inflows (asset coupons and redemptions),
the outflows (benefit payments), the net gap, the running (cumulative) gap and a
coverage ratio. It supports liquidity planning for Defined Benefit plans, where
benefit outflows are relatively predictable and can be matched against the
scheduled cash flows of fixed-income assets.

Spot holdings modelled at ``t = 0`` (equities valued at market price) are not
scheduled cash flows and are therefore excluded from the timed ladder: they
represent immediately available liquidity rather than a dated inflow.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .balance import Balance
from .cashflows import CashFlowSchedule


@dataclass(frozen=True)
class LiquidityBucket:
    """Liquidity position of a single period of the ladder."""

    period: float
    inflows: float
    outflows: float
    net: float
    cumulative_net: float
    coverage_ratio: float | None
    shortfall: bool

    def as_dict(self) -> dict[str, float | bool | None]:
        return {
            "period": self.period,
            "inflows": self.inflows,
            "outflows": self.outflows,
            "net": self.net,
            "cumulative_net": self.cumulative_net,
            "coverage_ratio": self.coverage_ratio,
            "shortfall": self.shortfall,
        }


def _accumulate(schedule: CashFlowSchedule, width: float) -> dict[float, float]:
    """Sum a schedule's flows into periods of ``width`` years.

    A flow at time ``t`` falls into the period ``(p - width, p]`` labelled by its
    upper bound ``p = ceil(t / width) * width``. Flows at ``t <= 0`` are ignored.
    """
    acc: dict[float, float] = {}
    for cf in schedule.flows:
        if cf.time <= 0:
            continue
        period = float(math.ceil(cf.time / width) * width)
        acc[period] = acc.get(period, 0.0) + cf.amount
    return acc


def liquidity_ladder(
    balance: Balance,
    horizon: float | None = None,
    bucket_width: float = 1.0,
) -> list[LiquidityBucket]:
    """Build the liquidity ladder of asset inflows versus liability outflows.

    Parameters
    ----------
    balance:
        The asset and liability cash-flow schedules.
    horizon:
        Optional upper bound (in years) on the periods reported.
    bucket_width:
        Width of each period, in years (``1.0`` for annual buckets).
    """
    if bucket_width <= 0:
        raise ValueError("bucket_width must be positive.")
    inflow = _accumulate(balance.assets, bucket_width)
    outflow = _accumulate(balance.liabilities, bucket_width)
    periods = sorted(set(inflow) | set(outflow))
    if horizon is not None:
        periods = [p for p in periods if p <= horizon + 1e-9]

    rows: list[LiquidityBucket] = []
    cumulative = 0.0
    for period in periods:
        inflows = inflow.get(period, 0.0)
        outflows = outflow.get(period, 0.0)
        net = inflows - outflows
        cumulative += net
        coverage = (inflows / outflows) if outflows > 0 else None
        rows.append(
            LiquidityBucket(
                period=period,
                inflows=inflows,
                outflows=outflows,
                net=net,
                cumulative_net=cumulative,
                coverage_ratio=coverage,
                shortfall=net < 0.0,
            )
        )
    return rows


def liquidity_summary(rows: list[LiquidityBucket]) -> dict[str, float | int | None]:
    """Aggregate a ladder into headline liquidity indicators."""
    total_inflows = sum(r.inflows for r in rows)
    total_outflows = sum(r.outflows for r in rows)
    shortfalls = [r for r in rows if r.shortfall]
    coverages = [r.coverage_ratio for r in rows if r.coverage_ratio is not None]
    return {
        "horizon": rows[-1].period if rows else 0.0,
        "total_inflows": total_inflows,
        "total_outflows": total_outflows,
        "total_coverage_ratio": (total_inflows / total_outflows) if total_outflows > 0 else None,
        "shortfall_periods": len(shortfalls),
        "first_shortfall_period": shortfalls[0].period if shortfalls else None,
        "min_coverage_ratio": min(coverages) if coverages else None,
    }
