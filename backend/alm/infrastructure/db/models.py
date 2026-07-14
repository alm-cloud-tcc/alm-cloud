"""ORM models for the ALM domain.

Tables follow the modular-monolith domains: users, portfolios/instruments
(assets), liability cohorts (passivos), versioned assumption sets
(premissas/cenarios) and an immutable calculation-run audit trail. Monetary
and rate fields use ``Numeric`` for precision.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    # Nullable: accounts created via Google (OIDC) sign-in have no local password.
    hashed_password: Mapped[str | None] = mapped_column(String(255))
    full_name: Mapped[str | None] = mapped_column(String(255))
    # Domain role: viewer, analyst, risk_manager, admin.
    role: Mapped[str] = mapped_column(String(32), default="analyst", nullable=False)
    # 'local' (email/password) or 'google' (GCP OIDC sign-in).
    auth_provider: Mapped[str] = mapped_column(String(32), default="local", nullable=False)
    picture: Mapped[str | None] = mapped_column(String(512))
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class Portfolio(Base):
    __tablename__ = "portfolios"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    instruments: Mapped[list["Instrument"]] = relationship(
        back_populates="portfolio", cascade="all, delete-orphan"
    )


class Instrument(Base):
    __tablename__ = "instruments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    portfolio_id: Mapped[int] = mapped_column(
        ForeignKey("portfolios.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    # 'fixed_rate_bond' | 'zero_coupon_bond' | 'inflation_linked_bond' | 'equity_spot'
    instrument_type: Mapped[str] = mapped_column(String(32), default="fixed_rate_bond")
    asset_class: Mapped[str] = mapped_column(String(64), default="renda_fixa")
    # Source market of the real security and its identifier (Tesouro label or B3 ticker).
    market: Mapped[str] = mapped_column(String(16), default="tesouro", nullable=False)
    ticker: Mapped[str | None] = mapped_column(String(128))
    # For bonds: face/redemption value. For equities: snapshot unit price (PU).
    face_value: Mapped[float] = mapped_column(Numeric(18, 6), nullable=False)
    coupon_rate: Mapped[float] = mapped_column(Numeric(12, 8), default=0)
    maturity_years: Mapped[float] = mapped_column(Float, nullable=False)
    frequency: Mapped[int] = mapped_column(Integer, default=1)
    quantity: Mapped[float] = mapped_column(Numeric(18, 6), default=1)

    portfolio: Mapped["Portfolio"] = relationship(back_populates="instruments")


class LiabilityCohort(Base):
    """Aggregated benefit obligation modelled as a (growing) annual stream."""

    __tablename__ = "liability_cohorts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    # Headcount decomposition (annual_payment = participants * avg_benefit). Nullable
    # for rows created before this decomposition existed.
    participants: Mapped[int | None] = mapped_column(Integer)
    avg_benefit: Mapped[float | None] = mapped_column(Numeric(18, 6))
    annual_payment: Mapped[float] = mapped_column(Numeric(18, 6), nullable=False)
    start_year: Mapped[float] = mapped_column(Float, nullable=False)
    end_year: Mapped[float] = mapped_column(Float, nullable=False)
    growth_rate: Mapped[float] = mapped_column(Numeric(12, 8), default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class AssumptionSet(Base):
    """Versioned actuarial/financial assumptions (source of truth for calcs).

    The discount curve is stored as JSON ``{tenor: rate}``; versioning provides
    traceability for reproducible calculations.
    """

    __tablename__ = "assumption_sets"
    __table_args__ = (UniqueConstraint("name", "version", name="uq_assumption_name_version"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    curve: Mapped[dict] = mapped_column(JSON, nullable=False)
    selic_rate: Mapped[float | None] = mapped_column(Numeric(12, 8))
    inflation_rate: Mapped[float | None] = mapped_column(Numeric(12, 8))
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class CalculationRun(Base):
    """Immutable audit record of a calculation run."""

    __tablename__ = "calculation_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(64), nullable=False)  # e.g. 'balance_dashboard'
    portfolio_id: Mapped[int | None] = mapped_column(ForeignKey("portfolios.id"))
    liability_cohort_id: Mapped[int | None] = mapped_column(ForeignKey("liability_cohorts.id"))
    assumption_set_id: Mapped[int | None] = mapped_column(ForeignKey("assumption_sets.id"))
    assumption_version: Mapped[int | None] = mapped_column(Integer)
    inputs: Mapped[dict] = mapped_column(JSON, default=dict)
    results: Mapped[dict] = mapped_column(JSON, default=dict)
    created_by: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
