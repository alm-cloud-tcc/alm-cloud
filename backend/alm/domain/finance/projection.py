"""Year-by-year run-off projection of the ALM balance.

Given the liability benefit stream (payments by year) and the current present
values of assets and liabilities, this projects how the *saldo patrimonial*
(surplus = assets - liabilities) evolves as benefits are disbursed.

Model (deterministic amortisation / roll-forward)
--------------------------------------------------
A single representative rate ``r`` is used - the flat-equivalent yield that
reprices the liabilities to their present value on the curve. Each year:

* ``assets_t      = assets_{t-1} * (1 + r) - benefit_t``
* ``liabilities_t = liabilities_{t-1} * (1 + r) - benefit_t``

Because the benefit is paid from both sides, the surplus compounds at ``r``
(``surplus_t = surplus_{t-1} * (1 + r)``) while the liability amortises toward
zero as the benefits are paid - an intuitive, auditable projection for ALM
reporting.
"""

from __future__ import annotations

from dataclasses import dataclass

from .balance import Balance
from .pricing import internal_rate_of_return, present_value
from .yield_curve import YieldCurve


@dataclass(frozen=True)
class ProjectionYear:
    year: int
    benefit: float
    assets: float
    liabilities: float
    surplus: float
    surplus_change: float

    def as_dict(self) -> dict[str, float]:
        return {
            "year": self.year,
            "benefit": self.benefit,
            "assets": self.assets,
            "liabilities": self.liabilities,
            "surplus": self.surplus,
            "surplus_change": self.surplus_change,
        }


def surplus_runoff_projection(balance: Balance, curve: YieldCurve) -> list[ProjectionYear]:
    """Project assets, liabilities and surplus year-by-year over the benefit horizon."""
    liabilities = balance.liabilities
    if not liabilities:
        return []

    benefits: dict[int, float] = {}
    for cf in liabilities.flows:
        year = int(round(cf.time))
        benefits[year] = benefits.get(year, 0.0) + cf.amount

    horizon = max(benefits) if benefits else 0
    if horizon <= 0:
        return []

    assets_pv = present_value(balance.assets, curve)
    liabilities_pv = present_value(balance.liabilities, curve)

    # Representative rate: the flat yield that reprices the liabilities to their
    # curve PV, so the obligation amortises to ~0 as benefits are paid.
    if liabilities_pv > 0:
        rate = internal_rate_of_return(liabilities, liabilities_pv)
    else:
        rate = curve.rate_at(1.0)

    # A benefit scheduled at year 0 is paid immediately at the baseline; it
    # cancels in the surplus (paid from both sides) but must not be dropped.
    benefit_0 = benefits.get(0, 0.0)
    assets = assets_pv - benefit_0
    liab = liabilities_pv - benefit_0
    baseline_surplus = assets - liab

    rows: list[ProjectionYear] = [
        ProjectionYear(
            year=0,
            benefit=benefit_0,
            assets=assets,
            liabilities=liab,
            surplus=baseline_surplus,
            surplus_change=0.0,
        )
    ]

    prev_surplus = baseline_surplus
    for year in range(1, horizon + 1):
        benefit = benefits.get(year, 0.0)
        assets = assets * (1.0 + rate) - benefit
        liab = liab * (1.0 + rate) - benefit
        surplus = assets - liab
        rows.append(
            ProjectionYear(
                year=year,
                benefit=benefit,
                assets=assets,
                liabilities=max(liab, 0.0),
                surplus=surplus,
                surplus_change=surplus - prev_surplus,
            )
        )
        prev_surplus = surplus

    return rows
