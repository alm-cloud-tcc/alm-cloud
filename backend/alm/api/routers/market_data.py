"""Public market-data ingestion and real-security search endpoints.

All sources are fetched live (Bacen SGS, Tesouro Direto, B3 via brapi); there is
no offline fallback. A :class:`MarketDataError` is mapped to HTTP 502 so a source
outage is explicit rather than silently faked.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from alm.api.deps import get_current_user, get_db, require_role
from alm.api.schemas import (
    BacenSnapshotOut,
    MarketAssumptionImportRequest,
    MarketAssumptionImportResponse,
    SecurityOut,
)
from alm.infrastructure.db.models import AssumptionSet
from alm.infrastructure.market_data import (
    B3EquityProvider,
    BacenSgsProvider,
    MarketDataError,
    TesouroProvider,
)
from alm.infrastructure.repositories import AssumptionRepository

router = APIRouter(prefix="/market-data", tags=["market-data"])


def _bad_gateway(exc: MarketDataError) -> HTTPException:
    return HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))


@router.get("/bacen-snapshot", response_model=BacenSnapshotOut)
def fetch_bacen_snapshot(_=Depends(require_role("risk_manager"))) -> BacenSnapshotOut:
    """Fetch live SELIC/IPCA and a derived nominal curve without persisting."""
    try:
        snapshot = BacenSgsProvider().latest_snapshot()
    except MarketDataError as exc:
        raise _bad_gateway(exc)
    return BacenSnapshotOut(
        selic_rate=snapshot.selic_rate,
        inflation_rate=snapshot.inflation_rate,
        curve=snapshot.curve,
        sources=snapshot.sources,
    )


@router.post("/assumptions", response_model=MarketAssumptionImportResponse, status_code=201)
def import_public_assumptions(
    payload: MarketAssumptionImportRequest,
    db: Session = Depends(get_db),
    _=Depends(require_role("risk_manager")),
) -> MarketAssumptionImportResponse:
    try:
        snapshot = BacenSgsProvider().latest_snapshot()
    except MarketDataError as exc:
        raise _bad_gateway(exc)
    repo = AssumptionRepository(db)
    version = repo.next_version(payload.name)
    description = payload.description or "Importado do Bacen SGS: SELIC/IPCA e curva nominal derivada."
    assumption = AssumptionSet(
        name=payload.name,
        version=version,
        description=description,
        curve=snapshot.curve,
        selic_rate=snapshot.selic_rate,
        inflation_rate=snapshot.inflation_rate,
    )
    persisted = repo.add(assumption)
    return MarketAssumptionImportResponse(
        assumption=persisted,
        source_metadata={
            **snapshot.sources,
            "selic_rate": snapshot.selic_rate,
            "inflation_rate": snapshot.inflation_rate,
        },
    )


@router.get("/securities/tesouro", response_model=list[SecurityOut])
def list_tesouro_securities(_=Depends(get_current_user)) -> list[SecurityOut]:
    """Live list of tradable Tesouro Direto securities."""
    try:
        securities = TesouroProvider().list_securities()
    except MarketDataError as exc:
        raise _bad_gateway(exc)
    return [SecurityOut(**s.as_dict()) for s in securities]


@router.get("/securities/b3", response_model=list[SecurityOut])
def search_b3_securities(
    search: str = Query(..., min_length=1, description="Ticker or company name fragment."),
    _=Depends(get_current_user),
) -> list[SecurityOut]:
    """Live search of B3 equities via brapi."""
    try:
        securities = B3EquityProvider().search_equities(search)
    except MarketDataError as exc:
        raise _bad_gateway(exc)
    return [SecurityOut(**s.as_dict()) for s in securities]
