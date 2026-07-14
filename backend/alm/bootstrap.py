"""Bootstrap helpers: create schema and seed initial data.

In production the schema is managed by Alembic migrations; ``create_all`` is a
convenience for local/dev runs and tests. Seeding inserts the admin user and the
(actuarial) liability cohorts, makes a best-effort **live** Bacen import of a base
assumption set, and builds a best-effort demo portfolio from **real securities**
(Tesouro Direto titles + B3 tickers). Everything market-related is live with no
offline fallback: if a source is unavailable at startup, that piece is simply
skipped and the user creates it from the application.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from alm.config import get_settings
from alm.infrastructure.db.base import Base
from alm.infrastructure.db.models import (
    AssumptionSet,
    Instrument,
    LiabilityCohort,
    Portfolio,
    User,
)
from alm.infrastructure.db.session import engine
from alm.infrastructure.market_data import (
    B3EquityProvider,
    BacenSgsProvider,
    MarketDataError,
    Security,
    TesouroProvider,
)
from alm.infrastructure.repositories import AssumptionRepository, UserRepository
from alm.infrastructure.security import hash_password

# B3 tickers used to seed an example equity sleeve (fetched live).
_SEED_B3_TICKERS = ("PETR4", "VALE3")


def create_schema() -> None:
    Base.metadata.create_all(bind=engine)


def seed(session: Session) -> None:
    settings = get_settings()
    users = UserRepository(session)
    if users.get_by_email(settings.seed_admin_email) is None:
        users.add(
            User(
                email=settings.seed_admin_email,
                hashed_password=hash_password(settings.seed_admin_password),
                full_name="Administrador ALM",
                role="admin",
            )
        )

    if session.query(LiabilityCohort).count() == 0:
        session.add_all(
            [
                LiabilityCohort(
                    name="Massa de assistidos BD",
                    description="Aposentados atuais: fluxo de beneficios anual (proxy).",
                    participants=25,
                    avg_benefit=18_000,
                    annual_payment=450_000,  # 25 * 18.000
                    start_year=1,
                    end_year=25,
                    growth_rate=0.02,
                ),
                LiabilityCohort(
                    name="Massa de ativos BD",
                    description="Participantes ativos: beneficios iniciam mais tarde, horizonte longo.",
                    participants=30,
                    avg_benefit=20_000,
                    annual_payment=600_000,  # 30 * 20.000
                    start_year=10,
                    end_year=40,
                    growth_rate=0.025,
                ),
            ]
        )
        session.commit()

    if session.query(AssumptionSet).count() == 0:
        _seed_bacen_assumption(session)

    if session.query(Portfolio).count() == 0:
        _seed_demo_portfolio(session)


def _seed_bacen_assumption(session: Session) -> None:
    """Best-effort live import of a base assumption set from Bacen (SELIC/IPCA)."""
    try:
        snapshot = BacenSgsProvider().latest_snapshot()
    except MarketDataError:
        return
    repo = AssumptionRepository(session)
    repo.add(
        AssumptionSet(
            name="Premissas base (Bacen)",
            version=repo.next_version("Premissas base (Bacen)"),
            description="Importado do Bacen SGS na inicializacao (SELIC/IPCA + curva nominal).",
            curve=snapshot.curve,
            selic_rate=snapshot.selic_rate,
            inflation_rate=snapshot.inflation_rate,
        )
    )
    session.commit()


def _seed_demo_portfolio(session: Session) -> None:
    """Best-effort demo portfolio from real Tesouro titles + B3 tickers (live)."""
    try:
        tesouro = TesouroProvider().list_securities()
        equities = _fetch_seed_equities()
    except MarketDataError:
        return

    ipca = next((s for s in tesouro if s.instrument_type == "inflation_linked_bond"), None)
    prefixado = next((s for s in tesouro if s.instrument_type == "zero_coupon_bond"), None)
    bonds = [s for s in (ipca, prefixado) if s is not None]
    if not bonds and not equities:
        return

    instruments: list[Instrument] = []
    for s in bonds:
        instruments.append(
            Instrument(
                name=s.name,
                instrument_type=s.instrument_type,
                asset_class="renda_fixa",
                market="tesouro",
                ticker=s.ticker,
                # Normalised par priced off the curve; the fetched PU/taxa are the snapshot.
                face_value=1000,
                coupon_rate=s.coupon_rate,
                maturity_years=s.maturity_years,
                frequency=s.frequency or 1,
                quantity=1,
            )
        )
    for s in equities:
        instruments.append(
            Instrument(
                name=s.name,
                instrument_type="equity_spot",
                asset_class="renda_variavel",
                market="b3_equity",
                ticker=s.ticker,
                face_value=s.unit_price,  # snapshot unit price
                coupon_rate=0,
                maturity_years=0,
                frequency=1,
                quantity=1000,
            )
        )

    session.add(
        Portfolio(
            name="Carteira BD (exemplo)",
            description="Ativos reais: titulos do Tesouro Direto e acoes da B3 (dados ao vivo).",
            instruments=instruments,
        )
    )
    session.commit()


def _fetch_seed_equities() -> list[Security]:
    """Resolve the demo B3 tickers to securities (with live prices)."""
    provider = B3EquityProvider()
    out: list[Security] = []
    for ticker in _SEED_B3_TICKERS:
        matches = provider.search_equities(ticker)
        chosen = next((m for m in matches if m.ticker == ticker), matches[0] if matches else None)
        if chosen is not None:
            out.append(chosen)
    return out
