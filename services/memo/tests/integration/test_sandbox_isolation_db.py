"""F01-T12 / TC-SEC-04 (F01-NR-11): a startup can only read its own memos. Another tenant's
memo id answers exactly like a non-existent id (404), so existence is not revealed.
Real Postgres as ``svc_memo`` under RLS, through the API."""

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
    own, other_startup, vc = f"startup-sandbox:{suffix}", f"startup-sandbox:{suffix}-b", f"vc-{suffix}"
    memo_ids = {}
    async with admin.begin() as conn:
        for tenant in (own, other_startup, vc):
            mid = uuid.uuid4()
            memo_ids[tenant] = mid
            await conn.execute(text(
                "INSERT INTO memos (id, tenant_id, startup_id, title, status, sections_json, generated_by, "
                "current_version, kind) VALUES (:id, :t, gen_random_uuid(), :title, 'draft', '{}', 'test', 1, :kind)"),
                # F05 (ck_memos_kind_tenant): memos in a startup workspace are founder improvement memos
                {"id": mid, "t": tenant, "title": f"memo of {tenant}",
                 "kind": "improvement" if tenant.startswith("startup-sandbox:") else "investment"})
    engine = service_engine("memo")
    try:
        yield engine, own, other_startup, vc, memo_ids
    finally:
        await engine.dispose()
        async with admin.begin() as conn:
            await conn.execute(text("DELETE FROM memos WHERE tenant_id = ANY(:t)"), {"t": [own, other_startup, vc]})
        await admin.dispose()


async def _get(engine, tenant, memo_id):
    from app.main import create_app

    app = create_app()
    bind_app(app, engine)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        return await c.get(f"/v1/memos/{memo_id}", headers={"x-test-tenant": tenant})


@pytest.mark.asyncio
async def test_startup_reads_its_own_memo(world):
    engine, own, other, vc, ids = world
    r = await _get(engine, own, ids[own])
    assert r.status_code == 200 and r.json()["title"] == f"memo of {own}"


@pytest.mark.asyncio
@pytest.mark.parametrize("target", ["other_startup", "vc", "missing"])
async def test_other_tenants_memo_looks_exactly_like_a_missing_one(world, target):
    engine, own, other, vc, ids = world
    memo_id = {"other_startup": ids[other], "vc": ids[vc], "missing": uuid.uuid4()}[target]
    r = await _get(engine, own, memo_id)
    missing_id = uuid.uuid4()
    missing = await _get(engine, own, missing_id)
    assert r.status_code == missing.status_code == 404
    # identical response once the caller-supplied id is masked → existence is not revealed
    assert r.text.replace(str(memo_id), "<id>") == missing.text.replace(str(missing_id), "<id>")
