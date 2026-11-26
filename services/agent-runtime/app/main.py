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
    logger.info("Agent Runtime service starting up")
    setup_tracing("vc-os-agent-runtime")
    yield
    logger.info("Agent Runtime service shutting down")


def create_app() -> FastAPI:
    app = FastAPI(
        title="VC-OS Agent Runtime",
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

    from app.api.router import router

    app.include_router(router)

    @app.get("/health")
    async def health():
        return {"status": "ok", "service": "agent-runtime"}

    return app


app = create_app()
