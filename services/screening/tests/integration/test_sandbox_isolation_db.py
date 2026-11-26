"""F01-T12 / TC-SEC-06 (F01-NR-10): the ranked pipeline never shows sandbox startups to a VC
firm (and vice versa). Real Postgres as ``svc_screening`` under RLS, through the API."""

import uuid

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import text

from shared.testing_tenancy import DB_URL, bind_app, provisioned_admin, service_engine

pytestmark = pytest.mark.skipif(not DB_URL, reason="VCOS_TEST_DATABASE_URL not set")


@pytest_asyncio.fixture
async def world():
    admin = await provisioned_admin()
    suffix = uuid.uuid4().hex[:8]
    vc, sandbox = f"vc-{suffix}", f"startup-sandbox:{suffix}"
    names = {vc: ["VcCo-1", "VcCo-2"], sandbox: ["SandboxCo"]}
    async with admin.begin() as conn:
        for tenant, startups in names.items():
            for name in startups:
                await conn.execute(text(
                    "INSERT INTO startups (id, tenant_id, name, sector, stage, geo, status) "
                    "VALUES (gen_random_uuid(), :t, :n, 'fintech', 'seed', 'US', 'active')"), {"t": tenant, "n": name})
    engine = service_engine("screening")
    try:
        yield engine, vc, sandbox, names
    finally:
        await engine.dispose()
        async with admin.begin() as conn:
            await conn.execute(text("DELETE FROM startups WHERE tenant_id = ANY(:t)"), {"t": [vc, sandbox]})
        await admin.dispose()


async def _ranked(engine, tenant):
    from app.main import create_app

    app = create_app()
    bind_app(app, engine)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        r = await c.get("/v1/pipeline/ranked", headers={"x-test-tenant": tenant})
    assert r.status_code == 200, r.text
    return sorted(item["startup"]["name"] for item in r.json())


@pytest.mark.asyncio
async def test_vc_firm_pipeline_has_no_sandbox_startups(world):
    engine, vc, sandbox, names = world
    assert await _ranked(engine, vc) == sorted(names[vc])


@pytest.mark.asyncio
async def test_sandbox_pipeline_has_no_vc_startups(world):
    engine, vc, sandbox, names = world
    assert await _ranked(engine, sandbox) == names[sandbox]
