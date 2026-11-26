"""FastAPI application entry point for the Entity Resolution service."""
from __future__ import annotations

import os
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from prometheus_fastapi_instrumentator import Instrumentator

from app.api.router import router
from app.consumers.ingestion_consumer import start_consumer, stop_consumer
from app.core.graph_builder import GraphBuilder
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
    # --- Startup ---
    await assert_unprivileged_db_role()  # F01-T06: refuse superuser / BYPASSRLS roles
    logger.info("Entity service starting up")

    # Initialise OpenTelemetry tracing.
    setup_tracing("vc-os-entity")

    # Build the Neo4j graph builder and store on app.state so routers
    # can access it via request.app.state.graph_builder.
    neo4j_uri = os.getenv("NEO4J_URI", "bolt://neo4j:7687")
    neo4j_user = os.getenv("NEO4J_USER", "neo4j")
    neo4j_password = os.getenv("NEO4J_PASSWORD", "password")

    graph_builder = GraphBuilder(
        uri=neo4j_uri,
        user=neo4j_user,
        password=neo4j_password,
    )
    app.state.graph_builder = graph_builder
    logger.info("Neo4j GraphBuilder initialised", uri=neo4j_uri)

    # Start the Kafka consumer background thread.
    consumer_thread = start_consumer()
    app.state.consumer_thread = consumer_thread
    # F29-NR-16: delete mentions / orphaned entities of documents deleted under retention
    from app.consumers.document_deleted_consumer import build_document_deleted_consumer

    deletion_consumer = build_document_deleted_consumer()
    deletion_consumer.start()

    yield  # Application runs here.

    # --- Shutdown ---
    logger.info("Entity service shutting down")

    stop_consumer()
    deletion_consumer.stop()

    # Close the Neo4j driver.
    try:
        await graph_builder.close()
    except Exception as exc:  # noqa: BLE001
        logger.warning("Error closing Neo4j driver", error=str(exc))

    logger.info("Entity service shutdown complete")


# ---------------------------------------------------------------------------
# Application factory
# ---------------------------------------------------------------------------


def create_app() -> FastAPI:
    app = FastAPI(
        title="VC-OS Entity Resolution & Knowledge Graph",
        description=(
            "Named-entity extraction, canonical resolution, "
            "and Neo4j knowledge-graph management for VC-OS."
        ),
        version="0.1.0",
        lifespan=lifespan,
    )

    # CORS — restrict in production via ALLOWED_ORIGINS env var.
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

    # Prometheus metrics — exposes /metrics automatically.
    Instrumentator().instrument(app).expose(app)

    # Health check (unauthenticated).
    @app.get("/health", tags=["ops"])
    async def health() -> dict:
        return {"status": "ok", "service": "entity"}

    # Domain routes.
    app.include_router(router)

    return app


app = create_app()
