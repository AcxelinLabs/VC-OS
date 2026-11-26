import os
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import Session

from shared.auth.middleware import CurrentUser, get_current_user

DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql+asyncpg://vcosadmin:changeme_dev@localhost:5432/vcos",
)

engine = create_async_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    pool_size=10,
    max_overflow=20,
    echo=os.getenv("SQL_ECHO", "false").lower() == "true",
)

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency — yields a scoped async DB session WITHOUT tenant context.

    Use only for non-tenant tables. Tenant tables must use ``get_tenant_db``
    (specs F01-T03/T04); after RLS (F01-T05) an unbound session sees no tenant rows.
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


# ---------------------------------------------------------------------------
# Tenant-bound sessions (specs F01-T03, requirements F01-NR-01 / NR-03 / NR-14)
# ---------------------------------------------------------------------------

TENANT_SETTING = "app.current_tenant"
_TENANT_INFO_KEY = "tenant_id"


class TenantSession(Session):
    """Sync session class behind tenant-bound AsyncSessions (see ``after_begin`` hook)."""


@event.listens_for(TenantSession, "after_begin")
def _bind_tenant_on_begin(session: Session, transaction, connection) -> None:
    """Bind the tenant at the start of EVERY transaction.

    ``set_config(…, is_local => true)`` scopes the value to the transaction, so a commit
    (which starts a new transaction) re-runs this hook, and a pooled connection never
    carries one tenant's value into another request. The tenant id is a bound
    parameter — never formatted into SQL (rule R-TEN-05).
    """
    tenant_id = session.info.get(_TENANT_INFO_KEY)
    if not tenant_id:
        raise RuntimeError("tenant-bound session used without a tenant_id")
    connection.execute(
        text("SELECT set_config(:name, :tenant_id, true)"),
        {"name": TENANT_SETTING, "tenant_id": tenant_id},
    )


def make_tenant_sessionmaker(bind: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(
        bind, class_=AsyncSession, sync_session_class=TenantSession, expire_on_commit=False
    )


TenantSessionLocal = make_tenant_sessionmaker(engine)


def thread_tenant_sessionmaker(pool_size: int = 2) -> tuple[async_sessionmaker[AsyncSession], AsyncEngine]:
    """A tenant sessionmaker on a NEW engine (same database and role) for a background thread.

    asyncpg connections belong to the event loop that opened them. Kafka consumers run their
    own loop in a thread; when they used the app's ``engine`` pool, connections opened on the
    consumer loop were later handed to HTTP requests → "Future attached to a different loop"
    and 500s (found by the F02-T08 end-to-end suite, 2026-11-19). The caller disposes the engine
    on its own loop when the thread stops.
    """
    own = create_async_engine(engine.url, pool_pre_ping=True, pool_size=pool_size, max_overflow=2,
                              echo=engine.echo)
    return make_tenant_sessionmaker(own), own


@asynccontextmanager
async def tenant_session(
    tenant_id: str,
    sessionmaker: async_sessionmaker[AsyncSession] | None = None,
) -> AsyncGenerator[AsyncSession, None]:
    """Async context manager for a tenant-bound session (consumers, jobs, scripts).

    Commits on success, rolls back on error. Fails closed on an empty tenant id.
    """
    if not tenant_id:
        raise ValueError("tenant_id is required for a tenant-bound session")
    factory = sessionmaker or TenantSessionLocal
    async with factory() as session:
        session.info[_TENANT_INFO_KEY] = tenant_id
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def get_tenant_db(
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency — a session bound to the verified token's tenant (F01-NR-01).

    The tenant comes only from the verified token (rule R-TEN-02).
    """
    async with tenant_session(user.tenant_id) as session:
        yield session
