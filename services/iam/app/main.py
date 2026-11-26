"""IAM Service — FastAPI application entry point.

Handles:
- Keycloak token validation and local JWT issuance
- ABAC permission evaluation
- Audit log storage and retrieval
"""

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from prometheus_fastapi_instrumentator import Instrumentator

from shared.utils.logging import get_logger
from shared.utils.tracing import setup_tracing
from shared.db.role_check import assert_unprivileged_db_role

from app.api.admin import router as admin_router
from app.api.console import router as console_router
from app.api.startup import router as startup_router
from app.api.router import router

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown lifecycle."""
    await assert_unprivileged_db_role()  # F01-T06: refuse superuser / BYPASSRLS roles
    service_name = os.getenv("SERVICE_NAME", "vc-os-iam")
    otel_enabled = os.getenv("OTEL_ENABLED", "true").lower() == "true"
    if otel_enabled:
        setup_tracing(service_name)
        logger.info("tracing_initialized", service=service_name)

    # F29-NR-09: notification requests from every service become in-app notifications
    from app.core.notifications import build_notification_consumer

    consumer = build_notification_consumer()
    consumer.start()
    logger.info("iam_service_startup", service=service_name)
    yield
    consumer.stop()
    from app.api.console import get_keycloak_admin

    await get_keycloak_admin().close()
    logger.info("iam_service_shutdown", service=service_name)


def create_app() -> FastAPI:
    app = FastAPI(
        title="VC-OS IAM Service",
        description="Security, Identity & Multi-Tenant Access Control",
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
    )

    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=os.getenv("CORS_ORIGINS", "*").split(","),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Prometheus metrics
    Instrumentator().instrument(app).expose(app, endpoint="/metrics")

    # Routers
    app.include_router(router)
    app.include_router(admin_router)  # F01-T11 tenant erasure (platform operators only)
    app.include_router(console_router)  # F29 administration console
    app.include_router(startup_router)  # F04 founder onboarding, consent, workspace
    from app.api.quota import router as quota_router

    app.include_router(quota_router)    # F06 founder quota (reserve / commit / release)
    from app.api.billing import router as billing_router

    app.include_router(billing_router)  # F06 plans, Stripe checkout and webhook (test mode)

    @app.get("/health", tags=["ops"])
    async def health() -> dict:
        return {"status": "ok", "service": "iam"}

    return app


app = create_app()
