"""Cash-flow value objects used across pricing, duration and matching.

A :class:`CashFlowSchedule` is an immutable sequence of dated cash flows, where
each flow is expressed as an amount occurring at a time ``t`` measured in years
from the valuation date. Time-in-years is the natural unit for present-value and
duration mathematics and keeps the domain free of calendar concerns.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


@dataclass(frozen=True)
class CashFlow:
    """A single cash flow occurring at ``time`` years from valuation.

    Positive amounts represent inflows (e.g. asset coupons/redemptions) and
    negative amounts represent outflows. For a liability schedule the benefit
    payments are typically modelled as positive amounts and interpreted as the
    obligation magnitude; the balance use cases decide the sign convention.
    """

    time: float
    amount: float

    def __post_init__(self) -> None:
        if self.time < 0:
            raise ValueError("Cash-flow time must be non-negative (years from valuation).")


@dataclass(frozen=True)
class CashFlowSchedule:
    """An ordered collection of cash flows.

    The schedule is normalised on construction: flows are sorted by time and
    flows sharing the same time are aggregated. This guarantees deterministic,
    reproducible numerical results.
    """

    flows: tuple[CashFlow, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        aggregated: dict[float, float] = {}
        for cf in self.flows:
            aggregated[cf.time] = aggregated.get(cf.time, 0.0) + cf.amount
        ordered = tuple(
            CashFlow(time=t, amount=aggregated[t]) for t in sorted(aggregated)
        )
        object.__setattr__(self, "flows", ordered)

    @classmethod
    def from_pairs(cls, pairs: list[tuple[float, float]] | list[list[float]]) -> "CashFlowSchedule":
        return cls(tuple(CashFlow(time=float(t), amount=float(a)) for t, a in pairs))

    @property
    def times(self) -> np.ndarray:
        return np.array([cf.time for cf in self.flows], dtype=float)

    @property
    def amounts(self) -> np.ndarray:
        return np.array([cf.amount for cf in self.flows], dtype=float)

    @property
    def total(self) -> float:
        return float(self.amounts.sum())

    def __len__(self) -> int:
        return len(self.flows)

    def __bool__(self) -> bool:
        return len(self.flows) > 0
