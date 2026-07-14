"""Yield-curve sensitivity analysis.

Produces tables of balance impacts under parallel and non-parallel curve
shifts. Each row reprices the assets and liabilities on the shifted curve and
reports the resulting present values and surplus change relative to the base
scenario.
"""

from __future__ import annotations

from dataclasses import dataclass

from .balance import Balance
from .pricing import present_value
from .yield_curve import YieldCurve


def _format_pp(bps: float) -> str:
    """Format a rate shift in percentage points (100 bps = 1 p.p.)."""
    pp = bps / 100.0
    if pp == 0:
        return "0 p.p."
    sign = "+" if pp > 0 else "-"
    body = f"{abs(pp):.2f}".replace(".", ",")
    return f"{sign}{body} p.p."


def _format_nonparallel_pp(short_bps: float, long_bps: float) -> str:
    return f"curto {_format_pp(short_bps)} / longo {_format_pp(long_bps)}"


@dataclass(frozen=True)
class SensitivityRow:
    label: str
    shift_bps: float | None
    assets_pv: float
    liabilities_pv: float
    surplus: float
    surplus_change: float
    surplus_change_pct: float
    short_shift_bps: float | None = None
    long_shift_bps: float | None = None

    def as_dict(self) -> dict[str, float | str | None]:
        return {
            "label": self.label,
            "shift_bps": self.shift_bps,
            "short_shift_bps": self.short_shift_bps,
            "long_shift_bps": self.long_shift_bps,
            "assets_pv": self.assets_pv,
            "liabilities_pv": self.liabilities_pv,
            "surplus": self.surplus,
            "surplus_change": self.surplus_change,
            "surplus_change_pct": self.surplus_change_pct,
        }


def parallel_shift_table(
    balance: Balance,
    curve: YieldCurve,
    shifts_bps: list[float] | tuple[float, ...] = (-100, -50, 0, 50, 100),
) -> list[SensitivityRow]:
    """Reprice the balance for each parallel shift (in basis points)."""
    base_surplus = balance.surplus_at(curve)
    rows: list[SensitivityRow] = []
    for bps in shifts_bps:
        shifted = curve.parallel_shift(bps / 10_000.0)
        a_pv = _pv_assets(balance, shifted)
        l_pv = _pv_liabilities(balance, shifted)
        surplus = a_pv - l_pv
        change = surplus - base_surplus
        change_pct = (change / base_surplus * 100.0) if base_surplus != 0 else 0.0
        rows.append(
            SensitivityRow(
                label=_format_pp(bps),
                shift_bps=float(bps),
                assets_pv=a_pv,
                liabilities_pv=l_pv,
                surplus=surplus,
                surplus_change=change,
                surplus_change_pct=change_pct,
            )
        )
    return rows


def nonparallel_shift_table(
    balance: Balance,
    curve: YieldCurve,
    scenarios: dict[str, tuple[float, float]] | None = None,
) -> list[SensitivityRow]:
    """Reprice the balance for non-parallel (steepener/flattener) shifts.

    ``scenarios`` maps a label to a ``(short_bps, long_bps)`` pair. Defaults to
    a steepener and a flattener of 50 bps at each end.
    """
    if scenarios is None:
        scenarios = {
            "steepener": (-50, 50),
            "flattener": (50, -50),
        }
    base_surplus = balance.surplus_at(curve)
    rows: list[SensitivityRow] = []
    for label, (short_bps, long_bps) in scenarios.items():
        shifted = curve.slope_shift(short_bps / 10_000.0, long_bps / 10_000.0)
        a_pv = _pv_assets(balance, shifted)
        l_pv = _pv_liabilities(balance, shifted)
        surplus = a_pv - l_pv
        change = surplus - base_surplus
        change_pct = (change / base_surplus * 100.0) if base_surplus != 0 else 0.0
        rows.append(
            SensitivityRow(
                label=f"{label} ({_format_nonparallel_pp(short_bps, long_bps)})",
                shift_bps=None,
                short_shift_bps=float(short_bps),
                long_shift_bps=float(long_bps),
                assets_pv=a_pv,
                liabilities_pv=l_pv,
                surplus=surplus,
                surplus_change=change,
                surplus_change_pct=change_pct,
            )
        )
    return rows


def _pv_assets(balance: Balance, curve: YieldCurve) -> float:
    return present_value(balance.assets, curve)


def _pv_liabilities(balance: Balance, curve: YieldCurve) -> float:
    return present_value(balance.liabilities, curve)
