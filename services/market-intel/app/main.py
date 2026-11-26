"""FastAPI application entry point for the Market & Competitive Intelligence service."""
from __future__ import annotations

import os
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from prometheus_fastapi_instrumentator import Instrumentator

from app.api.router import router
from shared.utils.logging import get_logger
from shared.utils.tracing import setup_tracing
from shared.db.role_check import assert_unprivileged_db_role

logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# Application lifespan
# ---------------------------------------------------------------------------


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Manage startup and shutdown resources."""
    await assert_unprivileged_db_role()  # F01-T06: refuse superuser / BYPASSRLS roles
    logger.info("Market-intel service starting up")
    setup_tracing("vc-os-market-intel")
    yield
    logger.info("Market-intel service shutting down")


# ---------------------------------------------------------------------------
# Application factory
# ---------------------------------------------------------------------------


def create_app() -> FastAPI:
    app = FastAPI(
        title="VC-OS Market & Competitive Intelligence",
        description=(
            "Market analysis, competitor extraction, trend summarisation, "
            "and peer comparison for VC-OS."
        ),
        version="0.1.0",
        lifespan=lifespan,
    )

    # CORS
    allowed_origins_raw = os.getenv("ALLOWED_ORIGINS", "*")
    allowed_origins = (
        [o.strip() for o in allowed_origins_raw.split(",")]
        if allowed_origins_raw != "*"
        else ["*"]
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Prometheus metrics
    Instrumentator().instrument(app).expose(app)

    # Health check (unauthenticated)
    @app.get("/health", tags=["ops"])
    async def health() -> dict:
        return {"status": "ok", "service": "market-intel"}

    # Domain routes
    app.include_router(router)

    return app


app = create_app()
