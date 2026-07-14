"""ALM balance: integrated valuation of assets and liabilities.

The balance is the central object of ALM for Defined Benefit plans: it holds an
asset cash-flow schedule and a liability cash-flow schedule and exposes the net
(asset minus liability) risk metrics that drive immunisation decisions.
"""

from __future__ import annotations

from dataclasses import dataclass

from .cashflows import CashFlowSchedule
from .duration import effective_convexity, effective_duration
from .pricing import present_value
from .yield_curve import YieldCurve


@dataclass(frozen=True)
class BalanceMetrics:
    assets_pv: float
    liabilities_pv: float
    surplus: float
    funding_ratio: float
    assets_duration: float
    liabilities_duration: float
    net_duration: float
    duration_gap: float
    assets_convexity: float
    liabilities_convexity: float

    def as_dict(self) -> dict[str, float]:
        return {
            "assets_pv": self.assets_pv,
            "liabilities_pv": self.liabilities_pv,
            "surplus": self.surplus,
            "funding_ratio": self.funding_ratio,
            "assets_duration": self.assets_duration,
            "liabilities_duration": self.liabilities_duration,
            "net_duration": self.net_duration,
            "duration_gap": self.duration_gap,
            "assets_convexity": self.assets_convexity,
            "liabilities_convexity": self.liabilities_convexity,
        }


@dataclass(frozen=True)
class Balance:
    """Asset/liability cash flows valued on a common yield curve."""

    assets: CashFlowSchedule
    liabilities: CashFlowSchedule

    def metrics(self, curve: YieldCurve, bump: float = 0.0001) -> BalanceMetrics:
        a_pv = present_value(self.assets, curve)
        l_pv = present_value(self.liabilities, curve)
        a_dur = effective_duration(self.assets, curve, bump)
        l_dur = effective_duration(self.liabilities, curve, bump)
        a_cvx = effective_convexity(self.assets, curve, bump)
        l_cvx = effective_convexity(self.liabilities, curve, bump)

        surplus = a_pv - l_pv
        funding_ratio = a_pv / l_pv if l_pv != 0 else float("inf")

        # Net (surplus) duration weights asset and liability durations by their
        # present values; expresses the sensitivity of the surplus itself.
        if surplus != 0:
            net_dur = (a_dur * a_pv - l_dur * l_pv) / surplus
        else:
            net_dur = 0.0
        # Duration gap on a dollar-duration basis, normalised by assets.
        duration_gap = a_dur - (l_pv / a_pv) * l_dur if a_pv != 0 else 0.0

        return BalanceMetrics(
            assets_pv=a_pv,
            liabilities_pv=l_pv,
            surplus=surplus,
            funding_ratio=funding_ratio,
            assets_duration=a_dur,
            liabilities_duration=l_dur,
            net_duration=net_dur,
            duration_gap=duration_gap,
            assets_convexity=a_cvx,
            liabilities_convexity=l_cvx,
        )

    def surplus_at(self, curve: YieldCurve) -> float:
        return present_value(self.assets, curve) - present_value(self.liabilities, curve)
