"""F01-T03: tenant-bound sessions against a real Postgres.

Run with VCOS_TEST_DATABASE_URL (e.g. the container from tools/db/verify_migrations.ps1
-KeepContainer). Skipped otherwise. These tests prove the tenant is bound to every
transaction and never leaks across pooled connections; "unbound session sees 0 rows"
needs RLS and is proven in F01-T05.
"""

import asyncio
import inspect
import os

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from shared.db import session as db_session
from shared.db.session import get_tenant_db, make_tenant_sessionmaker, tenant_session

DB_URL = os.environ.get("VCOS_TEST_DATABASE_URL")
needs_db = pytest.mark.skipif(not DB_URL, reason="VCOS_TEST_DATABASE_URL not set")
CURRENT = text("SELECT current_setting('app.current_tenant', true)")


@pytest_asyncio.fixture
async def engine():
    # pool_size=1, no overflow: every session reuses the SAME connection, so any
    # leak of the tenant setting across sessions would be visible.
    eng = create_async_engine(DB_URL, pool_size=1, max_overflow=0)
    yield eng
    await eng.dispose()


# ------------------------------------------------------------------ no database needed
@pytest.mark.asyncio
@pytest.mark.parametrize("tenant", ["", None])
async def test_empty_tenant_fails_closed(tenant):
    with pytest.raises(ValueError):
        async with tenant_session(tenant):  # type: ignore[arg-type]
            pass


def test_dependency_takes_tenant_from_verified_user_only():
    params = inspect.signature(get_tenant_db).parameters
    assert list(params) == ["user"]  # no request body / query parameter can supply a tenant


# ------------------------------------------------------------------ real Postgres
@needs_db
@pytest.mark.asyncio
async def test_tenant_is_bound_inside_the_transaction(engine):
    async with tenant_session("tenant-a", make_tenant_sessionmaker(engine)) as s:
        assert (await s.execute(CURRENT)).scalar() == "tenant-a"


@needs_db
@pytest.mark.asyncio
async def test_tenant_is_rebound_after_commit(engine):
    async with tenant_session("tenant-a", make_tenant_sessionmaker(engine)) as s:
        await s.execute(CURRENT)
        await s.commit()  # ends the transaction; the next statement starts a new one
        assert (await s.execute(CURRENT)).scalar() == "tenant-a"


@needs_db
@pytest.mark.asyncio
async def test_setting_does_not_leak_to_next_user_of_the_pooled_connection(engine):
    async with tenant_session("tenant-a", make_tenant_sessionmaker(engine)) as s:
        await s.execute(CURRENT)
    plain = async_sessionmaker(engine, expire_on_commit=False)
    async with plain() as s:
        value = (await s.execute(CURRENT)).scalar()
    assert value in (None, "")  # same physical connection, no tenant carried over


@needs_db
@pytest.mark.asyncio
async def test_unbound_plain_session_has_no_tenant(engine):
    async with async_sessionmaker(engine)() as s:
        assert (await s.execute(CURRENT)).scalar() in (None, "")


@needs_db
@pytest.mark.asyncio
async def test_concurrent_tenants_each_see_their_own_value():
    eng = create_async_engine(DB_URL, pool_size=4)
    factory = make_tenant_sessionmaker(eng)

    async def read(tenant: str) -> list[str]:
        seen = []
        for _ in range(20):
            async with tenant_session(tenant, factory) as s:
                seen.append((await s.execute(CURRENT)).scalar())
                await asyncio.sleep(0)
        return seen

    try:
        results = await asyncio.gather(*(read(f"tenant-{i}") for i in range(8)))
    finally:
        await eng.dispose()
    for i, seen in enumerate(results):
        assert set(seen) == {f"tenant-{i}"}


@needs_db
@pytest.mark.asyncio
async def test_tenant_value_is_a_bound_parameter_not_sql(engine):
    hostile = "x'); DROP TABLE raw_documents; --"
    async with tenant_session(hostile, make_tenant_sessionmaker(engine)) as s:
        assert (await s.execute(CURRENT)).scalar() == hostile
        assert (await s.execute(text("SELECT to_regclass('raw_documents') IS NOT NULL"))).scalar()


def test_module_exposes_default_tenant_sessionmaker():
    assert db_session.TenantSessionLocal is not None
