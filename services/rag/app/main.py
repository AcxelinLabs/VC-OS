import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from prometheus_fastapi_instrumentator import Instrumentator

from app.api.router import router
from app.consumers.ingestion_consumer import IngestionConsumer
from app.consumers.tenant_erasure_consumer import build_erasure_consumer
from app.core.bm25_index import BM25Index
from app.core.embedder import Embedder
from app.core.qdrant_store import QdrantStore
from app.core.rag_service import RAGService
from app.core.reranker import Reranker
from shared.db.session import TenantSessionLocal
from shared.utils.logging import get_logger
from shared.utils.tracing import setup_tracing
from shared.db.role_check import assert_unprivileged_db_role

logger = get_logger(__name__)

QDRANT_HOST = os.getenv("QDRANT_HOST", "qdrant")
QDRANT_PORT = int(os.getenv("QDRANT_PORT", "6333"))


@asynccontextmanager
async def lifespan(app: FastAPI):
    """FastAPI lifespan context manager: startup and shutdown logic."""
    # --- Startup ---
    await assert_unprivileged_db_role()  # F01-T06: refuse superuser / BYPASSRLS roles
    logger.info("rag_service_starting")

    # Initialise core components
    embedder = Embedder()
    qdrant = QdrantStore(host=QDRANT_HOST, port=QDRANT_PORT)
    bm25 = BM25Index()

    reranker = Reranker()  # model calls go through the per-request AI guard (F02)

    rag_service = RAGService(
        qdrant=qdrant,
        bm25=bm25,
        embedder=embedder,
        reranker=reranker,
    )

    # Ensure Qdrant collection exists
    try:
        await qdrant.ensure_collection()
        logger.info("rag_qdrant_collection_ready")
    except Exception as exc:
        logger.error("rag_qdrant_collection_error", error=str(exc))

    # Start Kafka consumer thread. It runs its OWN event loop, and async clients (Redis, httpx,
    # Qdrant) are bound to the loop that opened their connections: sharing the HTTP app's
    # embedder/Qdrant client made requests fail with "attached to a different loop" after the
    # consumer indexed a document (found by the F02-T08 suite, 2026-11-19). The consumer gets its
    # own clients (opened lazily on its loop, closed there on stop); BM25 and the reranker are shared.
    consumer_embedder = Embedder()
    consumer_qdrant = QdrantStore(host=QDRANT_HOST, port=QDRANT_PORT)

    async def _close_consumer_clients() -> None:
        await consumer_embedder.close()
        await consumer_qdrant.close()

    consumer = IngestionConsumer(
        rag_service=RAGService(qdrant=consumer_qdrant, bm25=bm25, embedder=consumer_embedder, reranker=reranker),
        db_session_factory=TenantSessionLocal,  # F01-T08: tenant-bound sessions
        cleanup=_close_consumer_clients,
    )
    consumer.start()
    # F01-T11: forget an erased tenant's in-memory BM25 index on every instance.
    erasure_consumer = build_erasure_consumer(bm25, session_factory=TenantSessionLocal)
    erasure_consumer.start()
    # F29-NR-16: delete chunks, vectors, BM25 entries and cache keys of documents deleted under retention
    from app.consumers.document_deleted_consumer import build_document_deleted_consumer

    deletion_consumer = build_document_deleted_consumer(
        bm25, QdrantStore(host=QDRANT_HOST, port=QDRANT_PORT), session_factory=TenantSessionLocal)
    deletion_consumer.start()

    # Store references in app state
    app.state.rag_service = rag_service
    app.state.qdrant = qdrant
    app.state.embedder = embedder
    app.state.consumer = consumer

    logger.info("rag_service_started")

    yield

    # --- Shutdown ---
    logger.info("rag_service_shutting_down")

    consumer.stop()
    erasure_consumer.stop()
    deletion_consumer.stop()

    await embedder.close()
    await qdrant.close()

    logger.info("rag_service_stopped")


def create_app() -> FastAPI:
    """Factory function to create and configure the FastAPI application."""
    setup_tracing("vc-os-rag")

    app = FastAPI(
        title="VC-OS RAG Service",
        description="Document Intelligence & Production RAG for venture capital workflows.",
        version="0.1.0",
        lifespan=lifespan,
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
    Instrumentator().instrument(app).expose(app)

    # API routes
    app.include_router(router)

    # Health check
    @app.get("/health")
    async def health() -> dict:
        return {"status": "ok", "service": "rag"}

    return app


app = create_app()
