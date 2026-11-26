"""FastAPI application entry point for the Data Ingestion Platform."""
from __future__ import annotations

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from shared.db.role_check import assert_unprivileged_db_role
from shared.utils.logging import get_logger
from shared.utils.tracing import setup_tracing

from app.api.router import router

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    await assert_unprivileged_db_role()  # F01-T06: refuse superuser / BYPASSRLS roles
    logger.info("Ingestion service starting up.")
    # F02-T05: admin decisions on quarantined documents (release masked copy / keep)
    from app.consumers.approval_decision_consumer import start_consumer, stop_consumer

    start_consumer()
    # F29-NR-16: retention schedules from tenant settings, and the retention job on this event loop
    import asyncio

    from app.core.retention import RetentionJob, build_settings_consumer, run_forever

    settings_consumer = build_settings_consumer()
    settings_consumer.start()
    stop_retention = asyncio.Event()
    retention_task = asyncio.create_task(run_forever(RetentionJob(), stop_retention))
    yield
    stop_retention.set()
    await retention_task
    settings_consumer.stop()
    stop_consumer()
    logger.info("Ingestion service shutting down.")


# ---------------------------------------------------------------------------
# Application factory
# ---------------------------------------------------------------------------

def create_app() -> FastAPI:
    app = FastAPI(
        title="VC-OS Data Ingestion Platform",
        description="Handles document ingestion, parsing, deduplication, and metadata extraction.",
        version="0.1.0",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    # OpenTelemetry tracing
    setup_tracing(service_name="ingestion")

    # Prometheus metrics
    try:
        from prometheus_fastapi_instrumentator import Instrumentator

        Instrumentator().instrument(app).expose(app, endpoint="/metrics")
    except ImportError:
        logger.warning("prometheus_fastapi_instrumentator not installed; /metrics unavailable.")

    # Include main router
    app.include_router(router)

    # Health check
    @app.get("/health", tags=["ops"])
    async def health() -> JSONResponse:
        return JSONResponse(content={"status": "ok", "service": "ingestion"})

    return app


app = create_app()
