"""Persistence endpoints for portfolios, liability cohorts and assumptions.

These back the dashboard/report flows and provide the versioned source of
truth for calculations (assumptions).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from alm.api.deps import get_db, require_role
from alm.api.schemas import (
    AssumptionIn,
    AssumptionOut,
    LiabilityIn,
    LiabilityOut,
    PortfolioIn,
    PortfolioOut,
)
from alm.infrastructure.db.models import (
    AssumptionSet,
    Instrument,
    LiabilityCohort,
    Portfolio,
)
from alm.infrastructure.repositories import (
    AssumptionRepository,
    LiabilityRepository,
    PortfolioRepository,
)

router = APIRouter(tags=["catalog"])


# --------------------------- Portfolios (assets) --------------------------- #
@router.post("/portfolios", response_model=PortfolioOut, status_code=201)
def create_portfolio(
    payload: PortfolioIn,
    db: Session = Depends(get_db),
    _=Depends(require_role("analyst")),
) -> Portfolio:
    portfolio = Portfolio(name=payload.name, description=payload.description)
    portfolio.instruments = [
        Instrument(**inst.model_dump()) for inst in payload.instruments
    ]
    return PortfolioRepository(db).add(portfolio)


@router.get("/portfolios", response_model=list[PortfolioOut])
def list_portfolios(db: Session = Depends(get_db)) -> list[Portfolio]:
    return PortfolioRepository(db).list()


@router.get("/portfolios/{portfolio_id}", response_model=PortfolioOut)
def get_portfolio(portfolio_id: int, db: Session = Depends(get_db)) -> Portfolio:
    portfolio = PortfolioRepository(db).get(portfolio_id)
    if portfolio is None:
        raise HTTPException(status_code=404, detail="Portfolio not found")
    return portfolio


@router.put("/portfolios/{portfolio_id}", response_model=PortfolioOut)
def update_portfolio(
    portfolio_id: int,
    payload: PortfolioIn,
    db: Session = Depends(get_db),
    _=Depends(require_role("analyst")),
) -> Portfolio:
    repo = PortfolioRepository(db)
    portfolio = repo.get(portfolio_id)
    if portfolio is None:
        raise HTTPException(status_code=404, detail="Portfolio not found")
    portfolio.name = payload.name
    portfolio.description = payload.description
    # Replace the instrument set; cascade delete-orphan removes the old rows.
    portfolio.instruments = [Instrument(**inst.model_dump()) for inst in payload.instruments]
    return repo.update(portfolio)


@router.delete("/portfolios/{portfolio_id}", status_code=204, response_class=Response)
def delete_portfolio(
    portfolio_id: int,
    db: Session = Depends(get_db),
    _=Depends(require_role("risk_manager")),
):
    repo = PortfolioRepository(db)
    portfolio = repo.get(portfolio_id)
    if portfolio is None:
        raise HTTPException(status_code=404, detail="Portfolio not found")
    repo.delete(portfolio)


# --------------------------- Liabilities ----------------------------------- #
@router.post("/liabilities", response_model=LiabilityOut, status_code=201)
def create_liability(
    payload: LiabilityIn,
    db: Session = Depends(get_db),
    _=Depends(require_role("analyst")),
) -> LiabilityCohort:
    cohort = LiabilityCohort(**payload.model_dump())
    return LiabilityRepository(db).add(cohort)


@router.get("/liabilities", response_model=list[LiabilityOut])
def list_liabilities(db: Session = Depends(get_db)) -> list[LiabilityCohort]:
    return LiabilityRepository(db).list()


@router.get("/liabilities/{cohort_id}", response_model=LiabilityOut)
def get_liability(cohort_id: int, db: Session = Depends(get_db)) -> LiabilityCohort:
    cohort = LiabilityRepository(db).get(cohort_id)
    if cohort is None:
        raise HTTPException(status_code=404, detail="Liability cohort not found")
    return cohort


@router.put("/liabilities/{cohort_id}", response_model=LiabilityOut)
def update_liability(
    cohort_id: int,
    payload: LiabilityIn,
    db: Session = Depends(get_db),
    _=Depends(require_role("analyst")),
) -> LiabilityCohort:
    repo = LiabilityRepository(db)
    cohort = repo.get(cohort_id)
    if cohort is None:
        raise HTTPException(status_code=404, detail="Liability cohort not found")
    for field, value in payload.model_dump().items():
        setattr(cohort, field, value)
    return repo.update(cohort)


@router.delete("/liabilities/{cohort_id}", status_code=204, response_class=Response)
def delete_liability(
    cohort_id: int,
    db: Session = Depends(get_db),
    _=Depends(require_role("risk_manager")),
):
    repo = LiabilityRepository(db)
    cohort = repo.get(cohort_id)
    if cohort is None:
        raise HTTPException(status_code=404, detail="Liability cohort not found")
    repo.delete(cohort)


# --------------------------- Assumptions (versioned) ----------------------- #
@router.post("/assumptions", response_model=AssumptionOut, status_code=201)
def create_assumption(
    payload: AssumptionIn,
    db: Session = Depends(get_db),
    _=Depends(require_role("risk_manager")),
) -> AssumptionSet:
    repo = AssumptionRepository(db)
    version = repo.next_version(payload.name)
    assumption = AssumptionSet(
        name=payload.name,
        version=version,
        description=payload.description,
        curve={str(k): float(v) for k, v in payload.curve.items()},
        selic_rate=payload.selic_rate,
        inflation_rate=payload.inflation_rate,
    )
    return repo.add(assumption)


@router.get("/assumptions", response_model=list[AssumptionOut])
def list_assumptions(db: Session = Depends(get_db)) -> list[AssumptionSet]:
    return AssumptionRepository(db).list()


@router.get("/assumptions/{assumption_id}", response_model=AssumptionOut)
def get_assumption(assumption_id: int, db: Session = Depends(get_db)) -> AssumptionSet:
    assumption = AssumptionRepository(db).get(assumption_id)
    if assumption is None:
        raise HTTPException(status_code=404, detail="Assumption set not found")
    return assumption


@router.delete("/assumptions/{assumption_id}", status_code=204, response_class=Response)
def delete_assumption(
    assumption_id: int,
    db: Session = Depends(get_db),
    _=Depends(require_role("risk_manager")),
):
    repo = AssumptionRepository(db)
    assumption = repo.get(assumption_id)
    if assumption is None:
        raise HTTPException(status_code=404, detail="Assumption set not found")
    repo.delete(assumption)
