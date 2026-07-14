"""Pydantic v2 schemas (request/response contracts).

These define the OpenAPI contract for the REST API. Field validation centralises
input checking at the API boundary.
"""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator


# --------------------------------------------------------------------------- #
# Shared value objects
# --------------------------------------------------------------------------- #
class CurvePoint(BaseModel):
    tenor: float = Field(..., gt=0, description="Maturity in years.")
    rate: float = Field(..., description="Annual spot rate (decimal, e.g. 0.11).")


class CashFlowInput(BaseModel):
    time: float = Field(..., ge=0, description="Years from valuation.")
    amount: float


class YieldCurveInput(BaseModel):
    points: list[CurvePoint] = Field(..., min_length=1)

    @field_validator("points")
    @classmethod
    def _unique_increasing(cls, v: list[CurvePoint]) -> list[CurvePoint]:
        tenors = [p.tenor for p in v]
        if len(set(tenors)) != len(tenors):
            raise ValueError("Curve tenors must be unique.")
        return v


# --------------------------------------------------------------------------- #
# Auth
# --------------------------------------------------------------------------- #
class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str


class UserOut(BaseModel):
    id: int
    email: str
    full_name: str | None = None
    role: str
    picture: str | None = None

    model_config = {"from_attributes": True}


class GoogleLoginRequest(BaseModel):
    credential: str = Field(..., description="Google ID token (GIS credential JWT).")


class AuthConfig(BaseModel):
    google_enabled: bool
    google_client_id: str


# --------------------------------------------------------------------------- #
# Interest rate risk
# --------------------------------------------------------------------------- #
class PresentValueRequest(BaseModel):
    cash_flows: list[CashFlowInput] = Field(..., min_length=1)
    curve: YieldCurveInput


class PresentValueResponse(BaseModel):
    present_value: float


class DurationRequest(BaseModel):
    cash_flows: list[CashFlowInput] = Field(..., min_length=1)
    curve: YieldCurveInput


class DurationResponse(BaseModel):
    present_value: float
    macaulay_duration: float
    modified_duration: float
    convexity: float
    effective_duration: float
    effective_convexity: float


class BalanceInput(BaseModel):
    assets: list[CashFlowInput] = Field(..., min_length=1)
    liabilities: list[CashFlowInput] = Field(..., min_length=1)
    curve: YieldCurveInput


class SensitivityRequest(BalanceInput):
    shifts_bps: list[float] = Field(default=[-100, -50, 0, 50, 100])


class SensitivityRow(BaseModel):
    label: str
    shift_bps: float | None = None
    short_shift_bps: float | None = None
    long_shift_bps: float | None = None
    assets_pv: float
    liabilities_pv: float
    surplus: float
    surplus_change: float
    surplus_change_pct: float


class BalanceMetricsResponse(BaseModel):
    assets_pv: float
    liabilities_pv: float
    surplus: float
    funding_ratio: float
    assets_duration: float
    liabilities_duration: float
    net_duration: float
    duration_gap: float
    assets_convexity: float
    liabilities_convexity: float


# --------------------------------------------------------------------------- #
# Scenarios / SELIC
# --------------------------------------------------------------------------- #
class SelicRequest(BalanceInput):
    deltas_bps: list[float] = Field(default=[-200, -100, -50, 0, 50, 100, 200])


class ScenarioRequest(BalanceInput):
    pass


# --------------------------------------------------------------------------- #
# Optimization
# --------------------------------------------------------------------------- #
class OptimizationRequest(BaseModel):
    covariance: list[list[float]] = Field(..., description="n x n covariance matrix.")
    expected_returns: list[float] | None = None
    target_return: float | None = None
    lower_bounds: list[float] | None = None
    upper_bounds: list[float] | None = None
    long_only: bool = True

    @field_validator("covariance")
    @classmethod
    def _square(cls, v: list[list[float]]) -> list[list[float]]:
        n = len(v)
        if any(len(row) != n for row in v):
            raise ValueError("Covariance matrix must be square.")
        return v


class OptimizationResponse(BaseModel):
    weights: list[float]
    expected_return: float
    variance: float
    volatility: float
    success: bool
    message: str


class PortfolioOptimizationRequest(BaseModel):
    portfolio_id: int
    tickers: list[str] | None = Field(
        default=None,
        description="Optional market tickers aligned to portfolio instruments.",
    )
    target_return: float | None = None
    max_weight: float = Field(
        default=0.60,
        gt=0,
        le=1,
        description="Documented concentration bound used as a regulatory-style proxy.",
    )


class PortfolioOptimizationResponse(OptimizationResponse):
    asset_names: list[str]
    tickers: list[str]
    lower_bounds: list[float]
    upper_bounds: list[float]
    source_metadata: dict[str, str | bool | float]
    # Current portfolio (before optimisation) for comparison / suggestions.
    current_weights: list[float]
    current_expected_return: float
    current_variance: float
    current_volatility: float


# --------------------------------------------------------------------------- #
# ALM-native (liability-driven) immunisation
# --------------------------------------------------------------------------- #
class ImmunizationRequest(BaseModel):
    portfolio_id: int
    liability_cohort_id: int
    assumption_set_id: int
    max_weight: float = Field(
        default=1.0,
        gt=0,
        le=1,
        description="Per-asset concentration bound (decimal).",
    )


class ImmunizationAssetRow(BaseModel):
    name: str
    ticker: str | None = None
    present_value: float
    duration: float
    current_weight: float
    optimal_weight: float


class ImmunizationResponse(BaseModel):
    assets: list[ImmunizationAssetRow]
    assets_pv: float
    liabilities_pv: float
    funding_ratio: float
    liabilities_duration: float
    assets_duration_before: float
    assets_duration_after: float
    duration_gap_before: float
    duration_gap_after: float
    surplus_volatility_before: float
    surplus_volatility_after: float
    success: bool
    message: str


# --------------------------------------------------------------------------- #
# Persistence: portfolios, liabilities, assumptions
# --------------------------------------------------------------------------- #
class InstrumentIn(BaseModel):
    name: str
    instrument_type: str = "fixed_rate_bond"
    asset_class: str = "renda_fixa"
    market: str = "tesouro"  # 'tesouro' | 'b3_equity'
    ticker: str | None = None
    face_value: float  # bonds: face value; equities: snapshot unit price
    coupon_rate: float = 0.0
    maturity_years: float = Field(default=0.0, ge=0)  # 0 for equities (equity_spot)
    frequency: int = 1
    quantity: float = 1.0


class InstrumentOut(InstrumentIn):
    id: int
    model_config = {"from_attributes": True}


class PortfolioIn(BaseModel):
    name: str
    description: str | None = None
    instruments: list[InstrumentIn] = Field(default_factory=list)


class PortfolioOut(BaseModel):
    id: int
    name: str
    description: str | None = None
    instruments: list[InstrumentOut] = Field(default_factory=list)
    model_config = {"from_attributes": True}


class LiabilityIn(BaseModel):
    name: str
    description: str | None = None
    # Headcount decomposition (optional): annual_payment = participants * avg_benefit.
    participants: int | None = Field(default=None, ge=0)
    avg_benefit: float | None = Field(default=None, ge=0)
    annual_payment: float = Field(..., gt=0)
    start_year: float = Field(..., ge=0)
    end_year: float = Field(..., gt=0)
    growth_rate: float = 0.0


class LiabilityOut(LiabilityIn):
    id: int
    model_config = {"from_attributes": True}


class AssumptionIn(BaseModel):
    name: str
    description: str | None = None
    curve: dict[str, float] = Field(..., description="Map tenor(years)->rate.")
    selic_rate: float | None = None
    inflation_rate: float | None = None


class AssumptionOut(BaseModel):
    id: int
    name: str
    version: int
    description: str | None = None
    curve: dict[str, float]
    selic_rate: float | None = None
    inflation_rate: float | None = None
    is_active: bool
    model_config = {"from_attributes": True}


class MarketAssumptionImportRequest(BaseModel):
    name: str = "Premissas Bacen"
    description: str | None = None


class MarketAssumptionImportResponse(BaseModel):
    assumption: AssumptionOut
    source_metadata: dict[str, str | bool | float]


class BacenSnapshotOut(BaseModel):
    """Live SELIC/IPCA and derived nominal curve from Bacen SGS (not persisted)."""

    selic_rate: float
    inflation_rate: float
    curve: dict[str, float]
    sources: dict[str, str]


class SecurityOut(BaseModel):
    """A real market security the UI can add to a portfolio."""

    market: str  # 'tesouro' | 'b3_equity'
    ticker: str
    name: str
    instrument_type: str
    unit_price: float
    coupon_rate: float = 0.0
    maturity_years: float = 0.0
    frequency: int = 1
    annual_rate: float | None = None
    currency: str = "BRL"


# --------------------------------------------------------------------------- #
# Dashboard / reports (persisted scenario)
# --------------------------------------------------------------------------- #
class DashboardQuery(BaseModel):
    portfolio_id: int
    liability_cohort_id: int
    assumption_set_id: int


# --------------------------------------------------------------------------- #
# Liquidity
# --------------------------------------------------------------------------- #
class LiquidityRequest(BaseModel):
    assets: list[CashFlowInput] = Field(..., min_length=1)
    liabilities: list[CashFlowInput] = Field(..., min_length=1)
    horizon: float | None = Field(default=None, gt=0, description="Upper bound in years.")
    bucket_width: float = Field(default=1.0, gt=0, description="Period width in years.")


class LiquidityPersistedQuery(DashboardQuery):
    horizon: float | None = Field(default=None, gt=0, description="Upper bound in years.")
    bucket_width: float = Field(default=1.0, gt=0, description="Period width in years.")


class CalculationRunOut(BaseModel):
    id: int
    kind: str
    assumption_version: int | None = None
    results: dict
    created_by: str | None = None
    created_at: str | None = None
    model_config = {"from_attributes": True}
