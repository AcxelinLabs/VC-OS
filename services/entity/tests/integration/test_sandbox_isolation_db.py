"""F01-T12 / TC-SEC-05 (F01-NR-10): graph traversal never crosses into a sandbox tenant.

Real Postgres as ``svc_entity`` under RLS; the graph store is stubbed to return a neighbour
that belongs to the sandbox tenant (simulating a Cypher scoping failure). The API must
drop it, because neighbours are re-loaded from Postgres for the caller's tenant.
The Cypher scoping itself is tested against a real Neo4j in the F01-T11 erasure suite.
"""

import uuid
from unittest.mock import AsyncMock, MagicMock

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
    ids = {"vc_root": uuid.uuid4(), "vc_neighbour": uuid.uuid4(), "sandbox_entity": uuid.uuid4()}
    async with admin.begin() as conn:
        for key, tenant in (("vc_root", vc), ("vc_neighbour", vc), ("sandbox_entity", sandbox)):
            await conn.execute(text(
                "INSERT INTO canonical_entities (id, tenant_id, entity_type, canonical_name, confidence, status, "
                "aliases, metadata_json) VALUES (:id, :t, 'startup', :n, 0.9, 'active', '[]', '{}')"),
                {"id": ids[key], "t": tenant, "n": key})
    engine = service_engine("entity")
    try:
        yield engine, vc, sandbox, ids
    finally:
        await engine.dispose()
        async with admin.begin() as conn:
            await conn.execute(text("DELETE FROM canonical_entities WHERE tenant_id = ANY(:t)"), {"t": [vc, sandbox]})
        await admin.dispose()


@pytest.mark.asyncio
async def test_neighbours_from_the_sandbox_tenant_are_never_returned(world):
    engine, vc, sandbox, ids = world
    from app.main import create_app

    app = create_app()
    bind_app(app, engine)
    graph = MagicMock()
    graph.get_neighbors = AsyncMock(return_value=[
        {"canonical_id": str(ids["vc_neighbour"]), "rel_type": "COMPETES_WITH", "confidence": 0.8},
        {"canonical_id": str(ids["sandbox_entity"]), "rel_type": "COMPETES_WITH", "confidence": 0.9},
    ])
    app.state.graph_builder = graph
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        r = await c.get(f"/v1/graph/neighbors/{ids['vc_root']}", headers={"x-test-tenant": vc})
    assert r.status_code == 200, r.text
    assert [n["entity"]["id"] for n in r.json()] == [str(ids["vc_neighbour"])]


@pytest.mark.asyncio
async def test_sandbox_user_cannot_start_a_traversal_from_a_vc_entity(world):
    engine, vc, sandbox, ids = world
    from app.main import create_app

    app = create_app()
    bind_app(app, engine)
    app.state.graph_builder = MagicMock(get_neighbors=AsyncMock(return_value=[]))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        r = await c.get(f"/v1/graph/neighbors/{ids['vc_root']}", headers={"x-test-tenant": sandbox})
    assert r.status_code == 404
    app.state.graph_builder.get_neighbors.assert_not_awaited()
