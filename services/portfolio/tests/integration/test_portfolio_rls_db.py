"""F01-T05 (portfolio first): the real portfolio API on a real Postgres with RLS, connected
as a NON-superuser role, so Postgres — not only the application filter — enforces isolation.

Needs VCOS_TEST_DATABASE_URL (superuser URL of a DB migrated to every head, e.g. from
tools/db/verify_migrations.ps1 -KeepContainer). Skipped otherwise.
"""

import os
import uuid
from typing import Annotated

import httpx
import pytest
import pytest_asyncio
from fastapi import Depends
from sqlalchemy import select, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from shared.auth.middleware import CurrentUser, get_current_user
from shared.db.session import get_tenant_db, make_tenant_sessionmaker, tenant_session

DB_URL = os.environ.get("VCOS_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="VCOS_TEST_DATABASE_URL not set")

PROBE_ROLE, PROBE_PASSWORD = "vcos_rls_probe", "probe_test_only"  # test-only role


def _user(tenant: str) -> CurrentUser:
    return CurrentUser(sub=f"user-{tenant}", tenant_id=tenant, email=f"{tenant}@example.com",
                       roles=["analyst"], name=tenant)


@pytest_asyncio.fixture
async def env():
    admin = create_async_engine(DB_URL)
    async with admin.begin() as conn:
        if not (await conn.execute(text("SELECT 1 FROM pg_roles WHERE rolname = :r"), {"r": PROBE_ROLE})).first():
            await conn.execute(text(f"CREATE ROLE {PROBE_ROLE} LOGIN PASSWORD '{PROBE_PASSWORD}' NOSUPERUSER NOBYPASSRLS"))
        await conn.execute(text(f"GRANT USAGE ON SCHEMA public TO {PROBE_ROLE}"))
        await conn.execute(text(f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {PROBE_ROLE}"))
    probe = create_async_engine(make_url(DB_URL).set(username=PROBE_ROLE, password=PROBE_PASSWORD))
    factory = make_tenant_sessionmaker(probe)
    suffix = uuid.uuid4().hex[:8]
    tenants = (f"pf-a-{suffix}", f"pf-b-{suffix}")
    current = {"user": _user(tenants[0])}

    from app.main import create_app

    app = create_app()

    async def _db(user: Annotated[CurrentUser, Depends(get_current_user)]):
        async with tenant_session(user.tenant_id, factory) as session:
            yield session

    app.dependency_overrides[get_current_user] = lambda: current["user"]
    app.dependency_overrides[get_tenant_db] = _db
    client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t")
    try:
        yield client, current, tenants, factory
    finally:
        await client.aclose()
        await probe.dispose()
        async with admin.begin() as conn:
            await conn.execute(text("DELETE FROM watchlist_configs WHERE tenant_id IN (:a, :b)"),
                               {"a": tenants[0], "b": tenants[1]})
        await admin.dispose()


@pytest.mark.asyncio
async def test_watchlist_round_trip_is_isolated_by_postgres(env):
    client, current, (tenant_a, tenant_b), factory = env
    startup_id = str(uuid.uuid4())

    current["user"] = _user(tenant_a)
    created = await client.post(f"/v1/portfolio/{startup_id}/watchlist",
                                json={"alert_thresholds_json": {"burn_rate": 1.5}, "monitoring_frequency": "daily"})
    assert created.status_code == 200, created.text
    assert (await client.get(f"/v1/portfolio/{startup_id}/watchlist")).json()["monitoring_frequency"] == "daily"

    # Tenant B: cannot see A's config, and creating its own for the same startup id works —
    # no unique-key error that would reveal A's row (watchlist uniqueness is per tenant).
    current["user"] = _user(tenant_b)
    assert (await client.get(f"/v1/portfolio/{startup_id}/watchlist")).json() is None
    own = await client.post(f"/v1/portfolio/{startup_id}/watchlist",
                            json={"alert_thresholds_json": {"burn_rate": 9.9}, "monitoring_frequency": "monthly"})
    assert own.status_code == 200, own.text

    current["user"] = _user(tenant_a)
    assert (await client.get(f"/v1/portfolio/{startup_id}/watchlist")).json()["monitoring_frequency"] == "daily"


@pytest.mark.asyncio
async def test_query_without_application_filter_still_returns_only_own_rows(env):
    """The design's layer-isolation test: application tenant filter removed → RLS alone holds."""
    from app.models.watchlist import WatchlistConfig

    client, current, (tenant_a, tenant_b), factory = env
    startup_id = str(uuid.uuid4())
    for tenant in (tenant_a, tenant_b):
        current["user"] = _user(tenant)
        resp = await client.post(f"/v1/portfolio/{startup_id}/watchlist", json={"alert_thresholds_json": {}})
        assert resp.status_code == 200, resp.text

    async with tenant_session(tenant_b, factory) as s:
        rows = (await s.execute(select(WatchlistConfig))).scalars().all()  # no tenant WHERE clause
    assert {r.tenant_id for r in rows} == {tenant_b}
