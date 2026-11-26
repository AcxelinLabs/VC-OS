"""F01-T10 / TC-SEC-09 (F01-NR-14): concurrent requests from two tenants on ONE service
instance never observe each other's tenant context.

One app instance, one engine with a deliberately small pool (3 connections, no overflow)
connected as ``svc_portfolio`` under RLS, so connections are constantly reused across
tenants. 200 interleaved operations run concurrently:
- real API calls (health list, own watchlist, the other tenant's watchlist id), and
- raw ``SELECT tenant_id FROM …`` with NO application filter, so any bleed of
  ``app.current_tenant`` between pooled sessions would surface as foreign rows.
Every result must belong to the caller's tenant, and the test also proves that the same
physical connections (backend pids) really served both tenants.

Needs VCOS_TEST_DATABASE_URL (superuser URL of a DB migrated to every head).
"""

import asyncio
import os
import random
import uuid
from typing import Annotated

import httpx
import pytest
import pytest_asyncio
from fastapi import Depends, Request
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from shared.auth.middleware import CurrentUser, get_current_user
from shared.db.provision import provision
from shared.db.roles import SERVICE_TABLES
from shared.db.session import get_tenant_db, make_tenant_sessionmaker, tenant_session

DB_URL = os.environ.get("VCOS_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="VCOS_TEST_DATABASE_URL not set")
SVC_PW = {s: f"{s.replace('-', '_')}_test_only" for s in SERVICE_TABLES}
OPERATIONS = 200
STARTUPS_PER_TENANT = 3


@pytest_asyncio.fixture
async def world():
    admin = create_async_engine(DB_URL, hide_parameters=True)
    async with admin.begin() as conn:
        await provision(conn, "owner_test_only", SVC_PW)
    suffix = uuid.uuid4().hex[:8]
    # Two VC firms: portfolio is VC-firm only (startup-sandbox tenants get 403 since F01-T12;
    # their isolation is covered by the sandbox suites).
    tenants = {f"vc-a-{suffix}": [], f"vc-b-{suffix}": []}
    async with admin.begin() as conn:
        for tenant, startups in tenants.items():
            for _ in range(STARTUPS_PER_TENANT):
                sid = uuid.uuid4()
                startups.append(str(sid))
                await conn.execute(text(
                    "INSERT INTO watchlist_configs (id, tenant_id, startup_id, alert_thresholds_json, "
                    "monitoring_frequency, notify_roles, active) VALUES (gen_random_uuid(), :t, :s, '{}', "
                    "'weekly', '[]', true)"), {"t": tenant, "s": sid})
                await conn.execute(text(
                    "INSERT INTO portfolio_health_scores (id, tenant_id, startup_id, overall_score, "
                    "dimensions_json, kpis_snapshot_json) VALUES (gen_random_uuid(), :t, :s, 50, '{}', '{}')"),
                    {"t": tenant, "s": sid})
    engine = create_async_engine(
        make_url(DB_URL).set(username="svc_portfolio", password=SVC_PW["portfolio"]),
        pool_size=3, max_overflow=0,
    )
    try:
        yield engine, tenants
    finally:
        await engine.dispose()
        async with admin.begin() as conn:
            for table in ("watchlist_configs", "portfolio_health_scores"):
                await conn.execute(text(f"DELETE FROM {table} WHERE tenant_id = ANY(:t)"), {"t": list(tenants)})
        await admin.dispose()


@pytest.mark.asyncio
async def test_interleaved_tenants_never_see_each_others_data(world):
    engine, tenants = world
    factory = make_tenant_sessionmaker(engine)
    pid_tenants: dict[int, set[str]] = {}

    from app.main import create_app

    app = create_app()

    async def _user(request: Request) -> CurrentUser:
        tenant = request.headers["x-test-tenant"]  # test-only override of the verified JWT
        return CurrentUser(sub=f"u-{tenant}", tenant_id=tenant, email="u@example.com", roles=["analyst"], name="u")

    async def _db(user: Annotated[CurrentUser, Depends(get_current_user)]):
        async with tenant_session(user.tenant_id, factory) as session:
            pid = (await session.execute(text("SELECT pg_backend_pid()"))).scalar()
            pid_tenants.setdefault(pid, set()).add(user.tenant_id)
            yield session

    app.dependency_overrides[get_current_user] = _user
    app.dependency_overrides[get_tenant_db] = _db
    names = list(tenants)
    rnd = random.Random(1409)
    problems: list[str] = []

    async def api_health(client, tenant):
        r = await client.get("/v1/portfolio/health", headers={"x-test-tenant": tenant})
        if r.status_code != 200:
            problems.append(f"health {tenant}: HTTP {r.status_code}")
            return
        got = {row["startup_id"] for row in r.json()}
        if got != set(tenants[tenant]):
            problems.append(f"health {tenant}: {r.status_code} {sorted(got)}")

    async def api_watchlist(client, tenant, own: bool):
        other = next(t for t in names if t != tenant)
        sid = rnd.choice(tenants[tenant] if own else tenants[other])
        r = await client.get(f"/v1/portfolio/{sid}/watchlist", headers={"x-test-tenant": tenant})
        body = r.json()
        if r.status_code != 200 or (own and (body is None or body["startup_id"] != sid)) or (not own and body is not None):
            problems.append(f"watchlist {tenant} own={own}: {r.status_code} {body}")

    async def raw_unfiltered(tenant):
        async with tenant_session(tenant, factory) as s:
            await asyncio.sleep(0)  # yield mid-transaction to maximise interleaving
            seen = set((await s.execute(text(
                "SELECT tenant_id FROM watchlist_configs UNION SELECT tenant_id FROM portfolio_health_scores"
            ))).scalars())
            pid = (await s.execute(text("SELECT pg_backend_pid()"))).scalar()
            pid_tenants.setdefault(pid, set()).add(tenant)
        if seen != {tenant}:
            problems.append(f"raw {tenant}: saw {sorted(seen)}")

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
        ops = []
        for i in range(OPERATIONS):
            tenant = names[i % 2]  # strict A/B interleave
            kind = rnd.choice(["health", "own", "other", "raw"])
            if kind == "health":
                ops.append(api_health(client, tenant))
            elif kind == "raw":
                ops.append(raw_unfiltered(tenant))
            else:
                ops.append(api_watchlist(client, tenant, own=(kind == "own")))
        await asyncio.gather(*ops)

    assert problems == []
    # The pool (3 connections) really was shared: some backend served both tenants.
    assert len(pid_tenants) <= 3
    assert any(len(ts) == 2 for ts in pid_tenants.values()), pid_tenants
