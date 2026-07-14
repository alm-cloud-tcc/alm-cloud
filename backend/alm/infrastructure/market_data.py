"""Live market-data adapters (no offline fallback).

Every source is fetched at runtime from a public provider:

* :class:`TesouroProvider` -- Brazilian government bonds from the Tesouro
  Transparente open dataset (NTN-B / LTN / NTN-F).
* :class:`B3EquityProvider` -- B3 equities from the brapi.dev API (search,
  quote and historical closes for returns/covariance).
* :class:`BacenSgsProvider` -- SELIC/IPCA from the Bacen SGS API.

There is intentionally **no synthetic/offline fallback**: when a source is
unavailable the provider raises :class:`MarketDataError`, which the API maps to
an HTTP 502/503 so failures are explicit rather than silently faked.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timezone

import httpx
import numpy as np

from alm.config import get_settings


class MarketDataError(RuntimeError):
    """Raised when a live market-data source cannot be reached or parsed."""


# --------------------------------------------------------------------------- #
# Normalised security DTO (what the UI adds to a portfolio)
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class Security:
    market: str  # 'tesouro' | 'b3_equity'
    ticker: str  # Tesouro title label or B3 ticker
    name: str
    instrument_type: str  # 'inflation_linked_bond' | 'zero_coupon_bond' | 'fixed_rate_bond' | 'equity_spot'
    unit_price: float  # PU (bonds) or last quote (equities)
    coupon_rate: float = 0.0
    maturity_years: float = 0.0
    frequency: int = 1
    annual_rate: float | None = None  # bond yield (a.a.), informational
    currency: str = "BRL"

    def as_dict(self) -> dict:
        return {
            "market": self.market,
            "ticker": self.ticker,
            "name": self.name,
            "instrument_type": self.instrument_type,
            "unit_price": self.unit_price,
            "coupon_rate": self.coupon_rate,
            "maturity_years": self.maturity_years,
            "frequency": self.frequency,
            "annual_rate": self.annual_rate,
            "currency": self.currency,
        }


def _years_until(maturity: date) -> float:
    today = datetime.now().date()
    return max((maturity - today).days / 365.25, 0.0)


# --------------------------------------------------------------------------- #
# Tesouro Direto (government bonds)
# --------------------------------------------------------------------------- #
class TesouroProvider:
    """Fetch Tesouro Direto securities from the Tesouro Transparente dataset.

    The CSV download URL is resolved dynamically from the CKAN ``package_show``
    API (so a rotated resource URL keeps working). An explicit ``tesouro_csv_url``
    setting, when provided, pins the CSV and skips discovery.
    """

    def __init__(self, timeout: float | None = None) -> None:
        settings = get_settings()
        self.explicit_url = settings.tesouro_csv_url
        self.ckan_base_url = settings.tesouro_ckan_base_url.rstrip("/")
        self.dataset_id = settings.tesouro_dataset_id
        self.timeout = timeout or settings.market_http_timeout

    def list_securities(self) -> list[Security]:
        rows = self._fetch_latest_rows()
        securities = [self._to_security(r) for r in rows]
        # Only titles still tradable (future maturity), sorted by maturity.
        securities = [s for s in securities if s.maturity_years > 0]
        securities.sort(key=lambda s: s.maturity_years)
        return securities

    def _resolve_csv_url(self) -> str:
        if self.explicit_url:
            return self.explicit_url
        url = f"{self.ckan_base_url}/api/3/action/package_show"
        try:
            resp = httpx.get(url, params={"id": self.dataset_id}, timeout=self.timeout)
            resp.raise_for_status()
            payload = resp.json()
            resources = payload["result"]["resources"]
        except Exception as exc:  # pragma: no cover - network dependent
            raise MarketDataError(
                f"Falha ao descobrir o recurso do Tesouro Direto (CKAN): {exc}"
            ) from exc
        csv_url = self._select_csv_resource(resources)
        if not csv_url:
            raise MarketDataError("Nenhum recurso CSV encontrado no dataset do Tesouro Direto.")
        return csv_url

    @staticmethod
    def _select_csv_resource(resources: list[dict]) -> str | None:
        """Pick the price/rate CSV resource URL from a CKAN resource list."""
        csvs = [
            r
            for r in resources
            if str(r.get("format", "")).lower() == "csv" and r.get("url")
        ]
        if not csvs:
            return None
        # Prefer the canonical "PrecoTaxaTesouroDireto" resource when present.
        for r in csvs:
            label = f"{r.get('name', '')} {r.get('url', '')}".lower()
            if "precotaxa" in label or "preco" in label:
                return r["url"]
        return csvs[0]["url"]

    def _fetch_csv_rows(self) -> list[dict]:
        csv_url = self._resolve_csv_url()
        try:
            resp = httpx.get(csv_url, timeout=self.timeout)
            resp.raise_for_status()
            text = resp.content.decode("latin-1")
        except Exception as exc:  # pragma: no cover - network dependent
            raise MarketDataError(f"Falha ao consultar o Tesouro Direto: {exc}") from exc

        import csv
        import io

        reader = csv.DictReader(io.StringIO(text), delimiter=";")
        rows: list[dict] = []
        for raw in reader:
            title = (raw.get("Tipo Titulo") or "").strip()
            maturity = (raw.get("Data Vencimento") or "").strip()
            base = (raw.get("Data Base") or "").strip()
            if not title or not maturity or not base:
                continue
            rows.append(raw)
        if not rows:
            raise MarketDataError("Tesouro Direto retornou um conjunto de dados vazio.")
        return rows

    def _fetch_latest_rows(self) -> list[dict]:
        # Keep only the most recent base date per title (the CSV is a full history).
        by_title: dict[str, dict] = {}
        for raw in self._fetch_csv_rows():
            title = raw["Tipo Titulo"].strip()
            maturity = raw["Data Vencimento"].strip()
            key = f"{title}|{maturity}"
            prev = by_title.get(key)
            if prev is None or _parse_br_date(raw["Data Base"]) > _parse_br_date(prev["Data Base"]):
                by_title[key] = raw
        return list(by_title.values())

    def pu_history(self, max_observations: int = 260) -> dict[str, np.ndarray]:
        """Daily PU series per Tesouro title label (oldest first), ~1 year by default."""
        grouped: dict[str, list[tuple[date, float]]] = {}
        for raw in self._fetch_csv_rows():
            security = self._to_security(raw)
            pu = security.unit_price
            if pu <= 0:
                continue
            base = _parse_br_date(raw["Data Base"].strip())
            grouped.setdefault(security.name, []).append((base, pu))

        if not grouped:
            raise MarketDataError("Tesouro Direto não retornou histórico de PU.")

        out: dict[str, np.ndarray] = {}
        for name, points in grouped.items():
            points.sort(key=lambda x: x[0])
            closes = np.asarray([p for _, p in points[-max_observations:]], dtype=float)
            if len(closes) > 2:
                out[name] = closes
        return out

    @staticmethod
    def _to_security(row: dict) -> Security:
        title = row["Tipo Titulo"].strip()
        maturity = _parse_br_date(row["Data Vencimento"].strip())
        years = _years_until(maturity)
        rate = _parse_br_number(row.get("Taxa Compra Manha") or row.get("Taxa Venda Manha") or "0")
        pu = _parse_br_number(
            row.get("PU Compra Manha") or row.get("PU Venda Manha") or row.get("PU Base Manha") or "0"
        )
        instrument_type, coupon, freq = _classify_tesouro(title, rate)
        label = f"{title} {maturity.year}"
        return Security(
            market="tesouro",
            ticker=label.replace(" ", "_"),
            name=label,
            instrument_type=instrument_type,
            unit_price=pu,
            coupon_rate=coupon,
            maturity_years=round(years, 4),
            frequency=freq,
            annual_rate=rate,
        )


def _classify_tesouro(title: str, annual_rate: float) -> tuple[str, float, int]:
    """Map a Tesouro title name to (instrument_type, coupon_rate, frequency)."""
    t = title.lower()
    if "ipca" in t:
        # NTN-B: inflation-linked. 'com Juros Semestrais' pays a real coupon.
        if "juros" in t:
            return "inflation_linked_bond", max(annual_rate, 0.0), 2
        return "inflation_linked_bond", 0.0, 1
    if "prefixado" in t:
        if "juros" in t:  # NTN-F: fixed coupon, semiannual
            return "fixed_rate_bond", max(annual_rate, 0.0), 2
        return "zero_coupon_bond", 0.0, 1  # LTN
    # Tesouro Selic (LFT): floating; modelled as a short-duration fixed proxy.
    return "fixed_rate_bond", max(annual_rate, 0.0), 1


def _parse_br_date(value: str) -> date:
    return datetime.strptime(value.strip(), "%d/%m/%Y").date()


def _parse_br_number(value: str) -> float:
    v = str(value).strip().replace(".", "").replace(",", ".")
    try:
        return float(v)
    except ValueError:
        return 0.0


# --------------------------------------------------------------------------- #
# B3 equities (brapi.dev)
# --------------------------------------------------------------------------- #
class B3EquityProvider:
    """Search and quote B3 equities via brapi.dev (live only)."""

    def __init__(self, timeout: float | None = None) -> None:
        settings = get_settings()
        self.base_url = settings.brapi_base_url.rstrip("/")
        self.token = settings.brapi_token
        self.timeout = timeout or settings.market_http_timeout

    def _params(self, extra: dict | None = None) -> dict:
        params = dict(extra or {})
        if self.token:
            params["token"] = self.token
        return params

    def search_equities(self, query: str, limit: int = 20) -> list[Security]:
        try:
            resp = httpx.get(
                f"{self.base_url}/quote/list",
                params=self._params({"search": query, "limit": limit, "sortBy": "volume", "sortOrder": "desc"}),
                timeout=self.timeout,
            )
            resp.raise_for_status()
            data = resp.json()
        except Exception as exc:  # pragma: no cover - network dependent
            raise MarketDataError(f"Falha ao buscar ações na B3 (brapi): {exc}") from exc

        stocks = data.get("stocks") or []
        results: list[Security] = []
        for s in stocks[:limit]:
            ticker = s.get("stock") or s.get("symbol")
            if not ticker:
                continue
            results.append(
                Security(
                    market="b3_equity",
                    ticker=ticker,
                    name=s.get("name") or ticker,
                    instrument_type="equity_spot",
                    unit_price=float(s.get("close") or 0.0),
                )
            )
        return results

    def quote(self, tickers: list[str]) -> dict[str, float]:
        """Latest price per ticker."""
        results = self._fetch_quote(tickers, extra={})
        prices: dict[str, float] = {}
        for item in results:
            sym = item.get("symbol")
            price = item.get("regularMarketPrice")
            if sym and price is not None:
                prices[sym] = float(price)
        if not prices:
            raise MarketDataError("brapi não retornou cotações para os tickers informados.")
        return prices

    def closes(self, tickers: list[str], range_: str = "1y") -> dict[str, np.ndarray]:
        """Daily close prices per ticker (oldest first).

        ``range_`` follows the brapi vocabulary (``3mo``, ``1y``, ``5y``,
        ``10y``, ``max``); it defaults to one year to preserve the behaviour of
        existing callers.
        """
        results = self._fetch_quote(
            tickers, extra={"range": range_, "interval": "1d", "fundamental": "false"}
        )
        series: dict[str, np.ndarray] = {}
        for item in results:
            sym = item.get("symbol")
            hist = item.get("historicalDataPrice") or []
            closes = [h["close"] for h in hist if h.get("close") is not None]
            if sym and len(closes) > 2:
                series[sym] = np.asarray(closes, dtype=float)
        if not series:
            raise MarketDataError("brapi não retornou histórico suficiente para os tickers.")
        return series

    def historical(self, tickers: list[str], range_: str = "1y") -> dict[str, list[tuple[date, float]]]:
        """Daily ``(date, close)`` pairs per ticker, oldest first.

        Unlike :meth:`closes`, this keeps the observation dates, which the
        forecasting study needs to align equity closes with macro series.
        """
        results = self._fetch_quote(
            tickers, extra={"range": range_, "interval": "1d", "fundamental": "false"}
        )
        series: dict[str, list[tuple[date, float]]] = {}
        for item in results:
            sym = item.get("symbol")
            hist = item.get("historicalDataPrice") or []
            points: list[tuple[date, float]] = []
            for h in hist:
                close = h.get("close")
                ts = h.get("date")
                if close is None or ts is None:
                    continue
                points.append((datetime.fromtimestamp(int(ts), tz=timezone.utc).date(), float(close)))
            if sym and len(points) > 2:
                points.sort(key=lambda x: x[0])
                series[sym] = points
        if not series:
            raise MarketDataError("brapi não retornou histórico suficiente para os tickers.")
        return series

    def covariance(self, tickers: list[str], annualize: bool = True):
        """Annualised mean returns and covariance from real daily closes."""
        series = self.closes(tickers)
        cols = [k for k in tickers if k in series] or list(series.keys())
        n = min(len(v) for v in series.values())
        matrix = np.column_stack([series[k][-n:] for k in cols])
        rets = np.diff(matrix, axis=0) / matrix[:-1]
        mean = rets.mean(axis=0)
        cov = np.cov(rets, rowvar=False, ddof=1)
        cov = np.atleast_2d(cov)
        if annualize:
            mean = mean * 252.0
            cov = cov * 252.0
        return mean, cov, cols

    def _fetch_quote(self, tickers: list[str], extra: dict) -> list[dict]:
        if not tickers:
            raise MarketDataError("Nenhum ticker informado.")
        symbols = ",".join(tickers)
        try:
            resp = httpx.get(
                f"{self.base_url}/quote/{symbols}",
                params=self._params(extra),
                timeout=self.timeout,
            )
            resp.raise_for_status()
            data = resp.json()
        except Exception as exc:  # pragma: no cover - network dependent
            raise MarketDataError(f"Falha ao consultar cotações na B3 (brapi): {exc}") from exc
        results = data.get("results") or []
        if not results:
            raise MarketDataError("brapi não retornou resultados para os tickers informados.")
        return results


# --------------------------------------------------------------------------- #
# Bacen SGS (SELIC / IPCA) -- live only
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class PublicRateSnapshot:
    """Public-rate snapshot used to create ALM assumptions."""

    selic_rate: float
    inflation_rate: float
    curve: dict[str, float]
    sources: dict[str, str] = field(default_factory=dict)


class BacenSgsProvider:
    """Fetch SELIC/IPCA from Bacen SGS (no offline fallback)."""

    SELIC_TARGET_CODE = 432
    IPCA_MONTHLY_CODE = 433
    BASE_URL = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{code}/dados/ultimos/{last}"

    def __init__(self, timeout: float | None = None) -> None:
        self.timeout = timeout or get_settings().market_http_timeout

    def latest_snapshot(self) -> PublicRateSnapshot:
        try:
            selic_rate = self._latest_percent(self.SELIC_TARGET_CODE) / 100.0
            monthly_ipca = self._latest_percent(self.IPCA_MONTHLY_CODE) / 100.0
        except Exception as exc:  # pragma: no cover - network dependent
            raise MarketDataError(f"Falha ao consultar o Bacen (SGS): {exc}") from exc
        inflation_rate = (1.0 + monthly_ipca) ** 12 - 1.0
        return self._snapshot_from_rates(selic_rate, inflation_rate)

    RANGE_URL = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{code}/dados"

    def historical_series(
        self,
        series_code: int,
        *,
        last: int | None = None,
        start: date | None = None,
        end: date | None = None,
    ) -> list[tuple[date, float]]:
        """Fetch a Bacen SGS series as ``(date, value)`` pairs, oldest first.

        Provide ``start``/``end`` to query a date window (the SGS API caps daily
        series at a ten-year window, so callers chunk longer ranges) or ``last``
        to request the most recent observations. Used by the forecasting study
        to obtain daily SELIC (code 432) and monthly IPCA (code 433) histories.
        """
        if start is not None and end is not None:
            url = self.RANGE_URL.format(code=series_code)
            params = {
                "formato": "json",
                "dataInicial": start.strftime("%d/%m/%Y"),
                "dataFinal": end.strftime("%d/%m/%Y"),
            }
        else:
            url = self.BASE_URL.format(code=series_code, last=last or 12)
            params = {"formato": "json"}
        try:
            response = httpx.get(url, params=params, timeout=self.timeout)
            response.raise_for_status()
            data = response.json()
        except Exception as exc:  # pragma: no cover - network dependent
            raise MarketDataError(f"Falha ao consultar o Bacen (SGS {series_code}): {exc}") from exc
        if not data:
            return []
        out: list[tuple[date, float]] = []
        for row in data:
            try:
                d = datetime.strptime(str(row["data"]).strip(), "%d/%m/%Y").date()
                v = float(str(row["valor"]).replace(",", "."))
            except (KeyError, ValueError):
                continue
            out.append((d, v))
        out.sort(key=lambda x: x[0])
        return out

    def _latest_percent(self, series_code: int, last: int = 12) -> float:
        url = self.BASE_URL.format(code=series_code, last=last)
        response = httpx.get(url, params={"formato": "json"}, timeout=self.timeout)
        response.raise_for_status()
        data = response.json()
        if not data:
            raise MarketDataError(f"Bacen SGS série {series_code} sem observações.")
        return float(str(data[-1]["valor"]).replace(",", "."))

    @staticmethod
    def _snapshot_from_rates(selic_rate: float, inflation_rate: float) -> PublicRateSnapshot:
        # Simple nominal curve derived from public macro assumptions; the spread
        # by tenor is fixed so a snapshot is a deterministic function of SELIC.
        term_premium = {
            "0.5": -0.0020,
            "1": 0.0000,
            "2": 0.0030,
            "3": 0.0060,
            "5": 0.0100,
            "10": 0.0150,
        }
        curve = {tenor: max(selic_rate + spread, 0.0001) for tenor, spread in term_premium.items()}
        return PublicRateSnapshot(
            selic_rate=selic_rate,
            inflation_rate=inflation_rate,
            curve=curve,
            sources={
                "selic": f"Bacen SGS {BacenSgsProvider.SELIC_TARGET_CODE}",
                "ipca": f"Bacen SGS {BacenSgsProvider.IPCA_MONTHLY_CODE}",
                "curve": "Curva nominal derivada da SELIC + prêmio de prazo fixo",
            },
        )
