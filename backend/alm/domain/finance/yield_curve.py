"""Yield-curve value object with interpolation and shift operations.

The curve stores annually-compounded spot (zero) rates indexed by tenor in
years. Discounting uses the convention ``DF(t) = (1 + z(t)) ** (-t)`` which is
the same convention an auditable reference spreadsheet would use, keeping
results comparable to independent calculations.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class YieldCurve:
    """An annually-compounded zero-coupon (spot) yield curve.

    Parameters
    ----------
    tenors:
        Strictly increasing maturities in years.
    rates:
        Annual spot rates (decimal, e.g. ``0.1175`` for 11.75%) for each tenor.
    """

    tenors: tuple[float, ...]
    rates: tuple[float, ...]

    def __post_init__(self) -> None:
        if len(self.tenors) != len(self.rates):
            raise ValueError("tenors and rates must have the same length.")
        if len(self.tenors) == 0:
            raise ValueError("A yield curve needs at least one point.")
        if list(self.tenors) != sorted(self.tenors):
            raise ValueError("tenors must be strictly increasing.")
        if len(set(self.tenors)) != len(self.tenors):
            raise ValueError("tenors must be unique.")

    @classmethod
    def flat(cls, rate: float, tenors: tuple[float, ...] = (0.5, 1, 2, 3, 5, 10, 20, 30)) -> "YieldCurve":
        return cls(tenors=tenors, rates=tuple(rate for _ in tenors))

    @classmethod
    def from_points(cls, points: dict[float, float]) -> "YieldCurve":
        items = sorted(points.items())
        return cls(tenors=tuple(float(t) for t, _ in items), rates=tuple(float(r) for _, r in items))

    def rate_at(self, t: float) -> float:
        """Linearly interpolated spot rate at tenor ``t`` (flat extrapolation)."""
        xs = np.array(self.tenors, dtype=float)
        ys = np.array(self.rates, dtype=float)
        if t <= xs[0]:
            return float(ys[0])
        if t >= xs[-1]:
            return float(ys[-1])
        return float(np.interp(t, xs, ys))

    def discount_factor(self, t: float) -> float:
        if t == 0:
            return 1.0
        return (1.0 + self.rate_at(t)) ** (-t)

    def parallel_shift(self, delta: float) -> "YieldCurve":
        """Return a new curve with ``delta`` (decimal) added to every rate."""
        return YieldCurve(tenors=self.tenors, rates=tuple(r + delta for r in self.rates))

    def slope_shift(self, short_delta: float, long_delta: float) -> "YieldCurve":
        """Return a non-parallel (steepener/flattener) shifted curve.

        The shift is linearly interpolated between the first tenor (receiving
        ``short_delta``) and the last tenor (receiving ``long_delta``).
        """
        first, last = self.tenors[0], self.tenors[-1]
        span = last - first
        new_rates = []
        for tenor, rate in zip(self.tenors, self.rates):
            if span == 0:
                bump = short_delta
            else:
                w = (tenor - first) / span
                bump = short_delta + w * (long_delta - short_delta)
            new_rates.append(rate + bump)
        return YieldCurve(tenors=self.tenors, rates=tuple(new_rates))

    def as_dict(self) -> dict[float, float]:
        return {t: r for t, r in zip(self.tenors, self.rates)}
