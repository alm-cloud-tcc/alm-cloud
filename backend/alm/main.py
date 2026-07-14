"""FastAPI application (composition root).

Wires the delivery layer (routers) to the application/infrastructure layers.
Cross-cutting concerns (CORS, error model, dependency wiring) live here, keeping
the domain free of framework details.
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from alm import __version__
from alm.application.jobs import recompute_balances
from alm.bootstrap import create_schema, seed
from alm.config import get_settings
from alm.api.routers import (
    auth,
    catalog,
    dashboard,
    forecasting,
    health,
    interest_rate,
    jobs,
    liquidity,
    market_data,
    optimization,
    scenarios,
)
from alm.infrastructure.db.session import SessionLocal
from alm.infrastructure.market_data import MarketDataError

settings = get_settings()
logger = logging.getLogger("alm.scheduler")


async def _scheduler_loop(interval_seconds: int) -> None:
    """Run the recomputation routine every ``interval_seconds`` while warm."""
    while True:
        await asyncio.sleep(interval_seconds)
        try:
            with SessionLocal() as session:
                summary = recompute_balances(session, created_by="scheduler")
            logger.info("Scheduled recompute: %s", summary)
        except Exception:  # pragma: no cover - defensive; never crash the loop
            logger.exception("Scheduled recompute failed")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Dev/local convenience: ensure schema exists and seed demo data. In
    # production the schema is owned by Alembic migrations.
    create_schema()
    try:
        with SessionLocal() as session:
            seed(session)
    except Exception:  # pragma: no cover - never block process boot on seed
        logging.getLogger("alm.bootstrap").exception(
            "Startup seed failed; continuing without demo data"
        )
    task: asyncio.Task | None = None
    if settings.scheduler_enabled:
        task = asyncio.create_task(_scheduler_loop(settings.scheduler_interval_seconds))
    try:
        yield
    finally:
        if task is not None:
            task.cancel()


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        description=(
            "Plataforma de gestao de ativos e passivos (ALM) para EFPCs - planos de "
            "Beneficio Definido."
        ),
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(ValueError)
    async def value_error_handler(request: Request, exc: ValueError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={"error": {"code": "validation_error", "message": str(exc)}},
        )

    @app.exception_handler(MarketDataError)
    async def market_data_error_handler(request: Request, exc: MarketDataError) -> JSONResponse:
        # A live market-data source is unavailable; there is no offline fallback.
        return JSONResponse(
            status_code=502,
            content={"error": {"code": "market_data_unavailable", "message": str(exc)}},
        )

    prefix = settings.api_v1_prefix
    app.include_router(health.router, prefix=prefix)
    app.include_router(auth.router, prefix=prefix)
    app.include_router(interest_rate.router, prefix=prefix)
    app.include_router(scenarios.router, prefix=prefix)
    app.include_router(optimization.router, prefix=prefix)
    app.include_router(market_data.router, prefix=prefix)
    app.include_router(catalog.router, prefix=prefix)
    app.include_router(liquidity.router, prefix=prefix)
    app.include_router(dashboard.router, prefix=prefix)
    app.include_router(jobs.router, prefix=prefix)
    app.include_router(forecasting.router, prefix=prefix)

    @app.get("/")
    def root() -> dict:
        return {
            "name": settings.app_name,
            "version": __version__,
            "docs": "/docs",
            "api": prefix,
        }

    return app


app = create_app()
