"""Convert API schemas into pure domain objects."""

from __future__ import annotations

from alm.api.schemas import BalanceInput, CashFlowInput, YieldCurveInput
from alm.domain.finance.balance import Balance
from alm.domain.finance.cashflows import CashFlowSchedule
from alm.domain.finance.yield_curve import YieldCurve


def to_schedule(cash_flows: list[CashFlowInput]) -> CashFlowSchedule:
    return CashFlowSchedule.from_pairs([(cf.time, cf.amount) for cf in cash_flows])


def to_curve(curve: YieldCurveInput) -> YieldCurve:
    return YieldCurve.from_points({p.tenor: p.rate for p in curve.points})


def to_balance(payload: BalanceInput) -> tuple[Balance, YieldCurve]:
    balance = Balance(
        assets=to_schedule(payload.assets),
        liabilities=to_schedule(payload.liabilities),
    )
    return balance, to_curve(payload.curve)
