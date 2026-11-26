"""F01-T14 finding 6 (+ get_entity mention load): another tenant's mention rows that point
at this tenant's entity are never returned and never moved by a merge.

Each test runs twice on a real Postgres:
- ``rls``:  as ``svc_entity`` — the production path (application filter + RLS);
- ``app``:  as the superuser, which BYPASSES RLS — so only the application filters are
            under test (defence in depth must hold on its own).
Needs VCOS_TEST_DATABASE_URL.
"""

import uuid

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from shared.testing_tenancy import DB_URL, bind_app, provisioned_admin, service_engine

pytestmark = pytest.mark.skipif(not DB_URL, reason="VCOS_TEST_DATABASE_URL not set")


@pytest_asyncio.fixture(params=["rls", "app"])
async def world(request):
    admin = await provisioned_admin()
    suffix = uuid.uuid4().hex[:8]
    a, b = f"vc-a-{suffix}", f"vc-b-{suffix}"
    ids = {k: uuid.uuid4() for k in ("source", "target", "mention_a", "mention_b")}
    async with admin.begin() as conn:
        for key in ("source", "target"):
            await conn.execute(text(
                "INSERT INTO canonical_entities (id, tenant_id, entity_type, canonical_name, confidence, status, "
                "aliases, metadata_json) VALUES (:id, :t, 'startup', :n, 0.9, 'active', '[]', '{}')"),
                {"id": ids[key], "t": a, "n": key})
        for key, tenant in (("mention_a", a), ("mention_b", b)):  # mention_b: tenant B → A's entity
            await conn.execute(text(
                "INSERT INTO entity_mentions (id, tenant_id, entity_id, document_id, raw_name, context_snippet, "
                "confidence, position_in_doc) VALUES (:id, :t, :e, gen_random_uuid(), :n, 'ctx', 0.8, 0)"),
                {"id": ids[key], "t": tenant, "e": ids["source"], "n": key})
    engine = service_engine("entity") if request.param == "rls" else create_async_engine(DB_URL)
    try:
        yield engine, admin, a, ids
    finally:
        await engine.dispose()
        async with admin.begin() as conn:
            await conn.execute(text("DELETE FROM entity_mentions WHERE id = ANY(:i)"),
                               {"i": [ids["mention_a"], ids["mention_b"]]})
            await conn.execute(text("UPDATE canonical_entities SET merged_into_id = NULL WHERE id = ANY(:i)"),
                               {"i": [ids["source"], ids["target"]]})
            await conn.execute(text("DELETE FROM canonical_entities WHERE id = ANY(:i)"),
                               {"i": [ids["source"], ids["target"]]})
        await admin.dispose()


def _client(engine):
    from app.main import create_app

    app = create_app()
    bind_app(app, engine)
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t")


@pytest.mark.asyncio
async def test_entity_detail_lists_only_own_tenant_mentions(world):
    engine, admin, a, ids = world
    async with _client(engine) as c:
        r = await c.get(f"/v1/entities/{ids['source']}", headers={"x-test-tenant": a})
    assert r.status_code == 200, r.text
    assert [m["id"] for m in r.json()["mentions"]] == [str(ids["mention_a"])]


@pytest.mark.asyncio
async def test_merge_moves_only_own_tenant_mentions(world):
    engine, admin, a, ids = world
    async with _client(engine) as c:
        r = await c.post("/v1/entities/merge", headers={"x-test-tenant": a},
                         json={"source_id": str(ids["source"]), "target_id": str(ids["target"]), "reason": "dup"})
    assert r.status_code == 200, r.text
    async with admin.connect() as conn:
        owner = dict((await conn.execute(text("SELECT id, entity_id FROM entity_mentions WHERE id = ANY(:i)"),
                                         {"i": [ids["mention_a"], ids["mention_b"]]})).all())
    assert owner[ids["mention_a"]] == ids["target"]   # own mention moved
    assert owner[ids["mention_b"]] == ids["source"]   # other tenant's mention untouched
