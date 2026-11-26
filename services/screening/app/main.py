"""FastAPI application entry point for the Startup Screening & Scoring Engine."""
from __future__ import annotations

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_fastapi_instrumentator import Instrumentator

from shared.utils.logging import get_logger
from shared.utils.tracing import setup_tracing
from shared.db.role_check import assert_unprivileged_db_role

from app.api.router import router

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown lifecycle."""
    await assert_unprivileged_db_role()  # F01-T06: refuse superuser / BYPASSRLS roles
    service_name = os.getenv("SERVICE_NAME", "vc-os-screening")
    otel_enabled = os.getenv("OTEL_ENABLED", "true").lower() == "true"
    if otel_enabled:
        setup_tracing(service_name)
    logger.info("Screening service starting up.")
    yield
    logger.info("Screening service shutting down.")


def create_app() -> FastAPI:
    application = FastAPI(
        title="VC-OS Startup Screening & Scoring Engine",
        description="Screens and scores startups for the VC-OS investment pipeline.",
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
    )

    # CORS
    allowed_origins = os.getenv("CORS_ORIGINS", "*").split(",")
    application.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Prometheus metrics
    Instrumentator().instrument(application).expose(application, endpoint="/metrics")

    # Include API router
    application.include_router(router)

    # Health check
    @application.get("/health", tags=["ops"])
    async def health() -> JSONResponse:
        return JSONResponse(content={"status": "ok", "service": "screening"})

    return application


app = create_app()
