"""Eval Service — FastAPI application entry point.

Handles:
- RAGAS-style retrieval and answer quality evaluation
- Hallucination detection via LLM judging
- Token cost and latency metric aggregation
- Observability for all VC-OS AI workflows
"""

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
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
    service_name = os.getenv("SERVICE_NAME", "vc-os-eval")
    otel_enabled = os.getenv("OTEL_ENABLED", "true").lower() == "true"
    if otel_enabled:
        setup_tracing(service_name)
        logger.info("tracing_initialized", service=service_name)

    # F19-NR-20: store per-tenant usage records for the weekly cost report.
    from app.consumers.usage_consumer import build_settings_consumer, build_usage_consumer

    # F29-NR-11: tenant budgets (from IAM settings events) for budget alerts
    consumers = [build_usage_consumer(), build_settings_consumer()]
    for consumer in consumers:
        consumer.start()
    logger.info("eval_service_startup", service=service_name)
    yield
    for consumer in consumers:
        consumer.stop()
    logger.info("eval_service_shutdown", service=service_name)


def create_app() -> FastAPI:
    app = FastAPI(
        title="VC-OS Eval Service",
        description="AI Evaluation, Observability & Guardrails",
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
    from app.api.platform_usage import router as platform_usage_router
    from app.api.usage import router as usage_router

    app.include_router(usage_router)
    app.include_router(platform_usage_router)  # F29-NR-12 platform cost (platform tenant only)

    @app.get("/health", tags=["ops"])
    async def health() -> dict:
        return {"status": "ok", "service": "eval"}

    return app


app = create_app()
