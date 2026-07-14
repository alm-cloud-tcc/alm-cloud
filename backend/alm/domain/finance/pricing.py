"""Present-value calculations for cash-flow schedules.

Two discounting modes are supported:

* **Flat rate** -- a single annually-compounded yield is applied to every flow.
  Used for analytical (closed-form) duration/convexity and for reference tests.
* **Curve** -- each flow is discounted by the interpolated spot rate at its own
  tenor. Used for ALM balance valuation under a (possibly shifted) yield curve.
"""

from __future__ import annotations

import numpy as np

from .cashflows import CashFlowSchedule
from .yield_curve import YieldCurve


def present_value_flat(schedule: CashFlowSchedule, rate: float) -> float:
    """Present value discounting all flows at a single annual ``rate``."""
    if not schedule:
        return 0.0
    t = schedule.times
    cf = schedule.amounts
    return float(np.sum(cf * (1.0 + rate) ** (-t)))


def present_value(schedule: CashFlowSchedule, curve: YieldCurve) -> float:
    """Present value discounting each flow by the spot rate at its tenor."""
    if not schedule:
        return 0.0
    dfs = np.array([curve.discount_factor(t) for t in schedule.times])
    return float(np.sum(schedule.amounts * dfs))


def internal_rate_of_return(schedule: CashFlowSchedule, price: float, *, guess: float = 0.1) -> float:
    """Solve for the flat yield that reprices ``schedule`` to ``price``.

    Uses a robust bisection on a wide bracket; suitable for the monotone
    price/yield relationship of fixed cash flows.
    """
    if not schedule:
        raise ValueError("Cannot compute IRR of an empty schedule.")

    def f(y: float) -> float:
        return present_value_flat(schedule, y) - price

    lo, hi = -0.99, 10.0
    flo, fhi = f(lo), f(hi)
    if flo * fhi > 0:
        # Fall back to the guess if no sign change is found in the bracket.
        return guess
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        fmid = f(mid)
        if abs(fmid) < 1e-12:
            return mid
        if flo * fmid < 0:
            hi, fhi = mid, fmid
        else:
            lo, flo = mid, fmid
    return 0.5 * (lo + hi)
