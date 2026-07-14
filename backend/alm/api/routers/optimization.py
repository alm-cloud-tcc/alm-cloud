"""Markowitz mean-variance optimisation."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from alm.api.deps import get_current_user, get_db
from alm.api.persisted import resolve_persisted_balance
from alm.api.schemas import (
    DashboardQuery,
    ImmunizationRequest,
    ImmunizationResponse,
    OptimizationRequest,
    OptimizationResponse,
    PortfolioOptimizationRequest,
    PortfolioOptimizationResponse,
)
from alm.application.mappers import instrument_to_schedule
from alm.application.portfolio_optimization import build_portfolio_markowitz_inputs
from alm.application.services import ImmunizationService, OptimizationService
from alm.infrastructure.db.models import CalculationRun, User
from alm.infrastructure.market_data import MarketDataError
from alm.infrastructure.repositories import CalculationRunRepository, PortfolioRepository

router = APIRouter(prefix="/optimization", tags=["Otimização de carteiras"])
service = OptimizationService()
immunization_service = ImmunizationService()


@router.post("/markowitz", response_model=OptimizationResponse)
def markowitz(req: OptimizationRequest, _=Depends(get_current_user)) -> OptimizationResponse:
    """Minimum-variance allocation for a target return with constraints."""
    try:
        result = service.optimize(
            cov=req.covariance,
            mu=req.expected_returns,
            target_return=req.target_return,
            lower_bounds=req.lower_bounds,
            upper_bounds=req.upper_bounds,
            long_only=req.long_only,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return OptimizationResponse(**result.as_dict())


@router.post("/markowitz/portfolio", response_model=PortfolioOptimizationResponse)
def markowitz_from_portfolio(
    req: PortfolioOptimizationRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> PortfolioOptimizationResponse:
    """Optimize a saved portfolio (Tesouro + B3) using live return history."""
    portfolio = PortfolioRepository(db).get(req.portfolio_id)
    if portfolio is None:
        raise HTTPException(status_code=404, detail="Portfolio not found")

    try:
        inputs = build_portfolio_markowitz_inputs(portfolio.instruments, req.tickers)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except MarketDataError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    n = len(inputs.asset_names)
    lower_bounds = [0.0 for _ in range(n)]
    upper_bounds = [req.max_weight for _ in range(n)]

    try:
        result = service.optimize(
            cov=inputs.covariance,
            mu=inputs.expected_returns,
            target_return=req.target_return,
            lower_bounds=lower_bounds,
            upper_bounds=upper_bounds,
            long_only=True,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    # Current portfolio stats (before optimisation) on the same mu/Sigma.
    current_w = inputs.current_weights
    current_variance = float(current_w @ inputs.covariance @ current_w)
    current_return = float(current_w @ inputs.expected_returns)

    source_metadata = {
        **inputs.source_metadata,
        "constraint": f"0 <= weight <= {req.max_weight}",
    }
    response = PortfolioOptimizationResponse(
        **result.as_dict(),
        asset_names=inputs.asset_names,
        tickers=inputs.tickers,
        lower_bounds=lower_bounds,
        upper_bounds=upper_bounds,
        source_metadata=source_metadata,
        current_weights=[float(w) for w in current_w],
        current_expected_return=current_return,
        current_variance=current_variance,
        current_volatility=float(current_variance**0.5),
    )
    CalculationRunRepository(db).add(
        CalculationRun(
            kind="optimization_markowitz_portfolio",
            portfolio_id=portfolio.id,
            inputs=req.model_dump(),
            results=response.model_dump(),
            created_by=user.email,
        )
    )
    return response


@router.post("/immunization", response_model=ImmunizationResponse)
def immunize_portfolio(
    req: ImmunizationRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ImmunizationResponse:
    """ALM-native optimisation: reallocate assets to immunise the surplus.

    Minimises the volatility of the *saldo patrimonial* under a set of yield-curve
    shifts (level + slope), matching the assets' rate sensitivity to the
    liabilities' — the liability-driven (LDI) alternative to Markowitz.
    """
    query = DashboardQuery(
        portfolio_id=req.portfolio_id,
        liability_cohort_id=req.liability_cohort_id,
        assumption_set_id=req.assumption_set_id,
    )
    portfolio, cohort, assumption, balance, curve = resolve_persisted_balance(db, query)

    expected_inflation = float(assumption.inflation_rate or 0.0)
    schedules = [
        instrument_to_schedule(i, expected_inflation) for i in portfolio.instruments
    ]
    names = [i.name for i in portfolio.instruments]
    tickers = [i.ticker for i in portfolio.instruments]

    try:
        result = immunization_service.immunize(
            asset_schedules=schedules,
            asset_names=names,
            liabilities=balance.liabilities,
            curve=curve,
            asset_tickers=tickers,
            max_weight=req.max_weight,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    response = ImmunizationResponse(**result.as_dict())
    CalculationRunRepository(db).add(
        CalculationRun(
            kind="optimization_immunization",
            portfolio_id=portfolio.id,
            liability_cohort_id=cohort.id,
            assumption_set_id=assumption.id,
            assumption_version=assumption.version,
            inputs=req.model_dump(),
            results=response.model_dump(),
            created_by=user.email,
        )
    )
    return response
