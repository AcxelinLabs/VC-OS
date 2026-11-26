from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from prometheus_fastapi_instrumentator import Instrumentator

from shared.utils.logging import get_logger
from shared.utils.tracing import setup_tracing
from shared.db.role_check import assert_unprivileged_db_role

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await assert_unprivileged_db_role()  # F01-T06: refuse superuser / BYPASSRLS roles
    logger.info("Approval service starting up")
    setup_tracing("vc-os-approval")
    # F02-NR-03: guard-flagged AI results become pending review items.
    from app.consumers.guard_review_consumer import build_guard_review_consumer
    # F02-T05: quarantined documents become admin-only review items.
    from app.consumers.quarantine_consumer import build_quarantine_consumer

    # F07-NR-02: memo submissions become publish_memo items for partners/admins.
    from app.consumers.approval_request_consumer import build_approval_request_consumer

    consumers = [build_guard_review_consumer(), build_quarantine_consumer(), build_approval_request_consumer()]
    for consumer in consumers:
        consumer.start()
    yield
    for consumer in consumers:
        consumer.stop()
    logger.info("Approval service shutting down")


def create_app() -> FastAPI:
    app = FastAPI(
        title="VC-OS Approval Service",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    Instrumentator().instrument(app).expose(app)

    from app.api.queue import router

    app.include_router(router)

    @app.get("/health")
    async def health():
        return {"status": "ok", "service": "approval"}

    return app


app = create_app()
