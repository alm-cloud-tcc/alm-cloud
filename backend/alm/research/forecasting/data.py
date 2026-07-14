"""Data acquisition and frozen snapshot for the forecasting study.

The study needs a long, reproducible daily history. The production platform
consumes brapi live, whose free tier caps history at three months, so the
offline study sources its extended equity history from Yahoo Finance (adjusted
closes, ten years) while keeping the same asset universe. Macro series (SELIC
and IPCA) come from the Bacen SGS API. This module fetches the histories once,
aligns equity closes with the macro series by trading date, and freezes
everything to a versioned snapshot (two Parquet files plus a metadata JSON). The
experiment then runs exclusively off the snapshot, which is what makes the
results reproducible.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

from alm.infrastructure.market_data import BacenSgsProvider

# Liquid, sector-diversified B3 blue chips (see the dissertation's asset
# universe). Diversification matters for the multivariate VAR and the
# covariance across assets.
DEFAULT_UNIVERSE: tuple[str, ...] = (
    "VALE3",  # mineração
    "PETR4",  # petróleo e gás
    "PRIO3",  # petróleo (independente)
    "ITUB4",  # banco
    "BBDC4",  # banco
    "BBAS3",  # banco (estatal)
    "B3SA3",  # infraestrutura de mercado
    "WEGE3",  # bens de capital
    "ABEV3",  # consumo (bebidas)
    "ELET3",  # energia elétrica
)

_SELIC_TARGET_CODE = 432  # meta Selic definida pelo Copom (% a.a.)
_IPCA_MONTHLY_CODE = 433  # IPCA mensal (% a.m.)

DATA_DIR = Path(__file__).resolve().parent / "data"
_PRICES_FILE = "prices.parquet"
_MACRO_FILE = "macro.parquet"
_META_FILE = "metadata.json"


@dataclass(frozen=True)
class Snapshot:
    """A frozen, reproducible view of the study's raw data."""

    prices: pd.DataFrame  # index: date; columns: tickers; values: close
    macro: pd.DataFrame  # index: date; columns: selic, ipca (daily, forward filled)
    metadata: dict


def _equities_frame(tickers: tuple[str, ...], period: str, retries: int) -> pd.DataFrame:
    """Fetch adjusted daily closes per ticker from Yahoo Finance.

    B3 tickers take the ``.SA`` suffix on Yahoo Finance. Adjusted closes
    (``auto_adjust=True``) account for splits and dividends, which is what a
    return series should be built on. Columns are stored under the plain ticker
    so the rest of the pipeline is source-agnostic.
    """
    import yfinance as yf

    columns: dict[str, pd.Series] = {}
    for ticker in tickers:
        frame = None
        for attempt in range(retries):
            try:
                frame = yf.download(
                    f"{ticker}.SA", period=period, interval="1d",
                    auto_adjust=True, progress=False,
                )
                if frame is not None and not frame.empty:
                    break
            except Exception:  # transient Yahoo hiccup
                pass
            time.sleep(2.0 * (attempt + 1))
        if frame is None or frame.empty:
            print(f"  ! {ticker}: sem dados")
            continue
        close = frame["Close"]
        if isinstance(close, pd.DataFrame):  # yfinance may return a 1-col frame
            close = close.iloc[:, 0]
        close = close.dropna()
        close.index = pd.to_datetime(close.index)
        columns[ticker] = pd.Series(close.to_numpy(dtype=float), index=close.index, name=ticker)
        print(f"  + {ticker}: {len(columns[ticker])} observações", flush=True)
    if not columns:
        raise RuntimeError("no equity histories were fetched")
    prices = pd.concat(columns.values(), axis=1).sort_index()
    prices.index.name = "date"
    return prices


def _fetch_sgs_windowed(
    provider: BacenSgsProvider, code: int, start: date, end: date
) -> list[tuple[date, float]]:
    """Fetch a daily SGS series across a range in <=5-year chunks.

    The SGS API caps daily series at a ten-year window per request, so wide
    ranges are split and concatenated.
    """
    points: list[tuple[date, float]] = []
    chunk_start = start
    while chunk_start <= end:
        chunk_end = min(date(chunk_start.year + 5, chunk_start.month, chunk_start.day), end)
        points.extend(provider.historical_series(code, start=chunk_start, end=chunk_end))
        # advance one day past the chunk end to avoid duplicate boundary points
        chunk_start = chunk_end + timedelta(days=1)
    return points


def _macro_frame(start: date, end: date, timeout: float) -> pd.DataFrame:
    """Fetch SELIC (daily) and IPCA (monthly) and forward fill onto a daily grid."""
    provider = BacenSgsProvider(timeout=timeout)
    selic = _fetch_sgs_windowed(provider, _SELIC_TARGET_CODE, start, end)
    ipca = provider.historical_series(_IPCA_MONTHLY_CODE, start=start, end=end)
    if not selic:
        raise RuntimeError("SELIC series came back empty")
    selic_s = pd.Series(
        [v for _, v in selic], index=pd.to_datetime([d for d, _ in selic]), name="selic"
    )
    ipca_s = pd.Series(
        [v for _, v in ipca], index=pd.to_datetime([d for d, _ in ipca]), name="ipca"
    )
    selic_s = selic_s[~selic_s.index.duplicated(keep="first")]
    ipca_s = ipca_s[~ipca_s.index.duplicated(keep="first")]
    union = selic_s.index.union(ipca_s.index)
    macro = pd.DataFrame(index=union)
    macro["selic"] = selic_s.reindex(union)
    macro["ipca"] = ipca_s.reindex(union)
    macro = macro.sort_index().ffill()
    macro.index.name = "date"
    return macro


def fetch_snapshot(
    tickers: tuple[str, ...] = DEFAULT_UNIVERSE,
    *,
    period: str = "10y",
    timeout: float = 60.0,
    retries: int = 3,
) -> Snapshot:
    """Fetch equity and macro histories and assemble a Snapshot."""
    prices = _equities_frame(tickers, period, retries)
    start = prices.index.min().date()
    end = prices.index.max().date()
    macro = _macro_frame(start, end, timeout)
    metadata = {
        "collected_at": datetime.now(tz=timezone.utc).isoformat(),
        "tickers": list(prices.columns),
        "period": period,
        "price_start": str(prices.index.min().date()),
        "price_end": str(prices.index.max().date()),
        "n_price_dates": int(prices.shape[0]),
        "macro_start": str(macro.index.min().date()),
        "macro_end": str(macro.index.max().date()),
        "sources": {
            "equities": "Yahoo Finance (yfinance), closes ajustados",
            "selic": f"Bacen SGS {_SELIC_TARGET_CODE}",
            "ipca": f"Bacen SGS {_IPCA_MONTHLY_CODE}",
        },
    }
    return Snapshot(prices=prices, macro=macro, metadata=metadata)


def save_snapshot(snapshot: Snapshot, directory: Path | None = None) -> Path:
    """Persist a snapshot to Parquet + JSON and return the directory."""
    directory = directory or DATA_DIR
    directory.mkdir(parents=True, exist_ok=True)
    snapshot.prices.to_parquet(directory / _PRICES_FILE)
    snapshot.macro.to_parquet(directory / _MACRO_FILE)
    (directory / _META_FILE).write_text(
        json.dumps(snapshot.metadata, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return directory


def load_snapshot(directory: Path | None = None) -> Snapshot:
    """Load a previously frozen snapshot from disk."""
    directory = directory or DATA_DIR
    prices = pd.read_parquet(directory / _PRICES_FILE)
    macro = pd.read_parquet(directory / _MACRO_FILE)
    metadata = json.loads((directory / _META_FILE).read_text(encoding="utf-8"))
    return Snapshot(prices=prices, macro=macro, metadata=metadata)


def snapshot_exists(directory: Path | None = None) -> bool:
    directory = directory or DATA_DIR
    return all((directory / f).exists() for f in (_PRICES_FILE, _MACRO_FILE, _META_FILE))


def _main() -> None:
    """Collect and freeze a snapshot: python -u -m alm.research.forecasting.data"""
    import sys

    from alm.config import get_settings

    get_settings.cache_clear()
    period = sys.argv[1] if len(sys.argv) > 1 else "10y"
    print(f"Coletando snapshot (period={period})...", flush=True)
    snapshot = fetch_snapshot(period=period)
    directory = save_snapshot(snapshot)
    m = snapshot.metadata
    print(f"OK -> {directory}", flush=True)
    print(f"tickers: {m['tickers']}", flush=True)
    print(f"preços: {m['price_start']} a {m['price_end']} (n={m['n_price_dates']})", flush=True)
    print(f"macro:  {m['macro_start']} a {m['macro_end']}", flush=True)


if __name__ == "__main__":
    _main()
