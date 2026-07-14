"""Duration and convexity metrics.

Both analytical (flat-yield) and effective (curve-reprice) variants are
provided. The analytical formulas serve as the independent reference against
which the effective measures are validated in the numerical test battery:

Macaulay duration (flat yield ``y``):
    D_mac = (1/PV) * sum_t [ t * CF_t / (1 + y)^t ]

Modified duration (annual compounding):
    D_mod = D_mac / (1 + y)

Convexity (annual compounding):
    C = (1/PV) * sum_t [ t * (t + 1) * CF_t / (1 + y)^(t + 2) ]

Effective duration/convexity (curve bump ``h``):
    D_eff = (PV(-h) - PV(+h)) / (2 * PV * h)
    C_eff = (PV(+h) + PV(-h) - 2 * PV) / (PV * h^2)
"""

from __future__ import annotations

import numpy as np

from .cashflows import CashFlowSchedule
from .pricing import present_value, present_value_flat
from .yield_curve import YieldCurve


def macaulay_duration(schedule: CashFlowSchedule, rate: float) -> float:
    pv = present_value_flat(schedule, rate)
    if pv == 0:
        return 0.0
    t = schedule.times
    cf = schedule.amounts
    weighted = np.sum(t * cf * (1.0 + rate) ** (-t))
    return float(weighted / pv)


def modified_duration(schedule: CashFlowSchedule, rate: float) -> float:
    return macaulay_duration(schedule, rate) / (1.0 + rate)


def convexity(schedule: CashFlowSchedule, rate: float) -> float:
    pv = present_value_flat(schedule, rate)
    if pv == 0:
        return 0.0
    t = schedule.times
    cf = schedule.amounts
    weighted = np.sum(t * (t + 1.0) * cf * (1.0 + rate) ** (-(t + 2.0)))
    return float(weighted / pv)


def effective_duration(schedule: CashFlowSchedule, curve: YieldCurve, bump: float = 0.0001) -> float:
    """Effective (curve-reprice) duration using a symmetric parallel bump."""
    pv = present_value(schedule, curve)
    if pv == 0:
        return 0.0
    pv_up = present_value(schedule, curve.parallel_shift(bump))
    pv_down = present_value(schedule, curve.parallel_shift(-bump))
    return float((pv_down - pv_up) / (2.0 * pv * bump))


def effective_convexity(schedule: CashFlowSchedule, curve: YieldCurve, bump: float = 0.0001) -> float:
    pv = present_value(schedule, curve)
    if pv == 0:
        return 0.0
    pv_up = present_value(schedule, curve.parallel_shift(bump))
    pv_down = present_value(schedule, curve.parallel_shift(-bump))
    return float((pv_up + pv_down - 2.0 * pv) / (pv * bump**2))


def price_change_estimate(
    pv: float, modified_dur: float, convexity_value: float, delta_y: float
) -> float:
    """Second-order Taylor estimate of the price change for a yield move.

    ``dP ≈ -D_mod * PV * dy + 0.5 * C * PV * dy^2``
    """
    return -modified_dur * pv * delta_y + 0.5 * convexity_value * pv * delta_y**2
