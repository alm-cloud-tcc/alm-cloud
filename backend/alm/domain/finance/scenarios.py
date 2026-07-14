"""Pre-defined adverse scenarios and SELIC sensitivity.

The platform works with a small catalogue of pre-defined adverse scenarios applied
as deterministic transformations of the base yield curve. This is deliberately
simple (no interactive scenario building) and fully reproducible.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from .balance import Balance
from .yield_curve import YieldCurve


@dataclass(frozen=True)
class Scenario:
    """A named, deterministic transformation of the base curve."""

    key: str
    name: str
    description: str
    transform: Callable[[YieldCurve], YieldCurve]


@dataclass(frozen=True)
class ScenarioResult:
    key: str
    name: str
    assets_pv: float
    liabilities_pv: float
    surplus: float
    surplus_change: float
    net_duration: float

    def as_dict(self) -> dict[str, float | str]:
        return {
            "key": self.key,
            "name": self.name,
            "assets_pv": self.assets_pv,
            "liabilities_pv": self.liabilities_pv,
            "surplus": self.surplus,
            "surplus_change": self.surplus_change,
            "net_duration": self.net_duration,
        }


def default_adverse_scenarios() -> list[Scenario]:
    """Three catalogued adverse scenarios.

    1. Sharp rise in interest rates (+200 bps parallel) -- the classic BD risk.
    2. Bear steepener -- short +100 bps, long +250 bps.
    3. Real-rate shock / inflation spike -- +150 bps parallel (proxy on the
       nominal curve used to discount benefit obligations).
    """
    return [
        Scenario(
            key="alta_juros",
            name="Alta acentuada de juros (+2 p.p.)",
            description="Deslocamento paralelo de +2 p.p. na curva de juros.",
            transform=lambda c: c.parallel_shift(0.02),
        ),
        Scenario(
            key="steepener",
            name="Abertura da curva (bear steepener)",
            description="Curto +1 p.p., longo +2,5 p.p. (inclinacao positiva).",
            transform=lambda c: c.slope_shift(0.01, 0.025),
        ),
        Scenario(
            key="choque_inflacao",
            name="Choque inflacionario (+1,5 p.p.)",
            description="Deslocamento paralelo de +1,5 p.p. como proxy de choque real.",
            transform=lambda c: c.parallel_shift(0.015),
        ),
    ]


def evaluate_scenarios(
    balance: Balance, curve: YieldCurve, scenarios: list[Scenario] | None = None
) -> list[ScenarioResult]:
    if scenarios is None:
        scenarios = default_adverse_scenarios()
    base_surplus = balance.surplus_at(curve)
    results: list[ScenarioResult] = []
    for sc in scenarios:
        shifted = sc.transform(curve)
        metrics = balance.metrics(shifted)
        results.append(
            ScenarioResult(
                key=sc.key,
                name=sc.name,
                assets_pv=metrics.assets_pv,
                liabilities_pv=metrics.liabilities_pv,
                surplus=metrics.surplus,
                surplus_change=metrics.surplus - base_surplus,
                net_duration=metrics.net_duration,
            )
        )
    return results


@dataclass(frozen=True)
class SelicSensitivityRow:
    delta_bps: float
    assets_pv: float
    liabilities_pv: float
    surplus: float
    surplus_change: float

    def as_dict(self) -> dict[str, float]:
        return {
            "delta_bps": self.delta_bps,
            "assets_pv": self.assets_pv,
            "liabilities_pv": self.liabilities_pv,
            "surplus": self.surplus,
            "surplus_change": self.surplus_change,
        }


def selic_sensitivity(
    balance: Balance,
    curve: YieldCurve,
    deltas_bps: list[float] | tuple[float, ...] = (-200, -100, -50, 0, 50, 100, 200),
) -> list[SelicSensitivityRow]:
    """Impact of SELIC moves modelled as parallel shifts of the nominal curve."""
    base_surplus = balance.surplus_at(curve)
    rows: list[SelicSensitivityRow] = []
    for bps in deltas_bps:
        shifted = curve.parallel_shift(bps / 10_000.0)
        m = balance.metrics(shifted)
        rows.append(
            SelicSensitivityRow(
                delta_bps=float(bps),
                assets_pv=m.assets_pv,
                liabilities_pv=m.liabilities_pv,
                surplus=m.surplus,
                surplus_change=m.surplus - base_surplus,
            )
        )
    return rows
