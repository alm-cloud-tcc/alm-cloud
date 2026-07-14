"""Build Markowitz inputs from a persisted portfolio (Tesouro + B3)."""

from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np

from alm.domain.finance.instruments import sample_covariance
from alm.infrastructure.db.models import Instrument
from alm.infrastructure.market_data import B3EquityProvider, MarketDataError, TesouroProvider

_TRADING_DAYS = 252.0


@dataclass(frozen=True)
class PortfolioMarkowitzInputs:
    expected_returns: np.ndarray
    covariance: np.ndarray
    asset_names: list[str]
    tickers: list[str]
    market_values: np.ndarray
    source_metadata: dict[str, str]

    @property
    def current_weights(self) -> np.ndarray:
        """Current allocation as fractions of total market value."""
        total = float(self.market_values.sum())
        if total <= 0:
            n = len(self.market_values)
            return np.full(n, 1.0 / n) if n else np.array([])
        return self.market_values / total


def _norm_label(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip().lower().replace("_", " "))


def _match_tesouro_label(label: str, candidates: dict[str, np.ndarray]) -> str | None:
    norm = _norm_label(label)
    for key in candidates:
        if _norm_label(key) == norm:
            return key
    years = re.findall(r"\d{4}", label)
    for key in candidates:
        kn = _norm_label(key)
        if years and not any(y in kn for y in years):
            continue
        if "ipca" in norm and "ipca" in kn:
            return key
        if "prefixado" in norm and "prefixado" in kn:
            return key
        if "selic" in norm and "selic" in kn:
            return key
    return None


def _annualize_returns(price_matrix: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    rets = np.diff(price_matrix, axis=0) / price_matrix[:-1]
    mean = rets.mean(axis=0) * _TRADING_DAYS
    cov = np.atleast_2d(sample_covariance(rets)) * _TRADING_DAYS
    return mean, cov


def build_portfolio_markowitz_inputs(
    instruments: list[Instrument],
    tickers: list[str] | None = None,
) -> PortfolioMarkowitzInputs:
    """Estimate mu and Sigma for all Tesouro titles and B3 equities in the portfolio."""
    b3 = [i for i in instruments if i.market == "b3_equity" and i.ticker]
    bonds = [i for i in instruments if i.market == "tesouro"]
    optimizable = bonds + b3
    if len(optimizable) < 2:
        raise ValueError(
            "A carteira precisa de ao menos 2 ativos otimizáveis (Tesouro ou ações B3)."
        )

    series: dict[str, np.ndarray] = {}
    sources: list[str] = []

    if bonds:
        tesouro_series = TesouroProvider().pu_history()
        for inst in bonds:
            key = _match_tesouro_label(inst.name, tesouro_series)
            if key is None:
                raise MarketDataError(
                    f"Histórico do Tesouro não encontrado para '{inst.name}'."
                )
            series[inst.name] = tesouro_series[key]
        sources.append("Tesouro Transparente (PU diário, ~1 ano)")

    if b3:
        b3_tickers = tickers or [i.ticker for i in b3]
        if len(b3_tickers) != len(b3):
            raise ValueError("Tickers must match the number of B3 equities.")
        b3_closes = B3EquityProvider().closes(b3_tickers)
        for inst in b3:
            ticker = inst.ticker
            if ticker not in b3_closes:
                raise MarketDataError(f"Histórico da B3 não encontrado para '{ticker}'.")
            series[inst.name] = b3_closes[ticker]
        sources.append("B3 (brapi, retornos diários, ~1 ano)")

    names = list(series.keys())
    n_obs = min(len(v) for v in series.values())
    if n_obs < 3:
        raise MarketDataError("Histórico insuficiente para estimar covariância da carteira.")

    matrix = np.column_stack([series[name][-n_obs:] for name in names])
    mean, cov = _annualize_returns(matrix)

    # Market value (current holdings) and ticker aligned to `names`.
    value_by_name = {
        i.name: float(i.face_value or 0.0) * float(i.quantity if i.quantity is not None else 1.0)
        for i in optimizable
    }
    ticker_by_name = {i.name: (i.ticker or i.name.replace(" ", "_")) for i in optimizable}
    market_values = np.array([value_by_name.get(name, 0.0) for name in names], dtype=float)
    tickers_out = [ticker_by_name.get(name, name.replace(" ", "_")) for name in names]

    return PortfolioMarkowitzInputs(
        expected_returns=mean,
        covariance=cov,
        asset_names=names,
        tickers=tickers_out,
        market_values=market_values,
        source_metadata={
            "return_source": " + ".join(sources),
            "observations": str(n_obs - 1),
        },
    )
