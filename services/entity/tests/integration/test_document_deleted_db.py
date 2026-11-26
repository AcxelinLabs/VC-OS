"""F29-NR-16: a deleted document's entity mentions go; entities left without mentions go with their
Neo4j nodes; entities still mentioned elsewhere, and other tenants, are untouched. Real Postgres
(svc_entity, RLS) and real Neo4j. Needs VCOS_TEST_DATABASE_URL, VCOS_TEST_NEO4J (+ password).
"""

import os
import uuid
from unittest.mock import MagicMock

import pytest
import pytest_asyncio
from neo4j import AsyncGraphDatabase
from sqlalchemy import text

from app.consumers.document_deleted_consumer import build_document_deleted_consumer
from app.core.graph_builder import GraphBuilder
from shared.db.session import make_tenant_sessionmaker
from shared.events.consumer import TenantEventConsumer
from shared.testing_live import require_live
from shared.testing_tenancy import provisioned_admin, service_engine


@pytest_asyncio.fixture
async def env():
    require_live("VCOS_TEST_DATABASE_URL", "VCOS_TEST_NEO4J")
    uri, pw = os.environ["VCOS_TEST_NEO4J"], os.environ.get("VCOS_TEST_NEO4J_PASSWORD", "")
    driver = AsyncGraphDatabase.driver(uri, auth=("neo4j", pw))
    admin = await provisioned_admin()
    engine = service_engine("entity")
    a, b = f"vc-{uuid.uuid4().hex[:8]}", f"vc-{uuid.uuid4().hex[:8]}"
    gone, kept = uuid.uuid4(), uuid.uuid4()
    only_gone, shared_e, b_entity = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    async with admin.begin() as conn:
        for tenant, eid, name in ((a, only_gone, "Acme"), (a, shared_e, "Beta"), (b, b_entity, "Acme")):
            await conn.execute(text(
                "INSERT INTO canonical_entities (id, tenant_id, entity_type, canonical_name, confidence, status) "
                "VALUES (:id, :t, 'company', :n, 0.9, 'active')"), {"id": eid, "t": tenant, "n": name})
        for tenant, eid, doc in ((a, only_gone, gone), (a, shared_e, gone), (a, shared_e, kept), (b, b_entity, gone)):
            await conn.execute(text(
                "INSERT INTO entity_mentions (id, tenant_id, entity_id, document_id, raw_name, context_snippet, confidence, "
                "position_in_doc) VALUES (gen_random_uuid(), :t, :e, :d, 'x', 'snippet text', 0.9, 0)"),
                {"t": tenant, "e": eid, "d": doc})
    async with driver.session() as s:
        for tenant, eid in ((a, only_gone), (a, shared_e), (b, b_entity)):
            await s.run("MERGE (e:Entity {tenant_id: $t, canonical_id: $c})", t=tenant, c=str(eid))
    consumer = build_document_deleted_consumer(
        graph_factory=lambda: GraphBuilder(uri=uri, user="neo4j", password=pw),
        session_factory=make_tenant_sessionmaker(engine), publisher=MagicMock())
    try:
        yield dict(consumer=consumer, admin=admin, driver=driver, a=a, b=b, gone=gone,
                   only_gone=only_gone, shared_e=shared_e, b_entity=b_entity)
    finally:
        await consumer.cleanup()
        async with driver.session() as s:
            await s.run("MATCH (e:Entity) WHERE e.tenant_id IN $ts DETACH DELETE e", ts=[a, b])
        await driver.close()
        await engine.dispose()
        async with admin.begin() as conn:
            await conn.execute(text("DELETE FROM entity_mentions WHERE tenant_id IN (:a, :b)"), {"a": a, "b": b})
            await conn.execute(text("DELETE FROM canonical_entities WHERE tenant_id IN (:a, :b)"), {"a": a, "b": b})
        await admin.dispose()


@pytest.mark.asyncio
async def test_mentions_and_orphaned_entities_are_removed_and_nothing_else(env):
    a, b = env["a"], env["b"]
    event = {"tenant_id": a, "document_id": str(env["gone"]), "reason": "retention"}
    assert await env["consumer"].process(event) == TenantEventConsumer.PROCESSED
    assert await env["consumer"].process(event) == TenantEventConsumer.PROCESSED      # redelivery

    async with env["admin"].connect() as conn:
        entities = set((await conn.execute(text("SELECT id FROM canonical_entities WHERE tenant_id IN (:a, :b)"),
                                           {"a": a, "b": b})).scalars())
        mentions = set((await conn.execute(text("SELECT tenant_id, entity_id FROM entity_mentions "
                                                "WHERE tenant_id IN (:a, :b)"), {"a": a, "b": b})).all())
    assert entities == {env["shared_e"], env["b_entity"]}                  # orphan gone; still-mentioned kept
    # a keeps only the mention from its other document; b's mention of the SAME document id is untouched
    assert mentions == {(a, env["shared_e"]), (b, env["b_entity"])}
    async with env["driver"].session() as s:
        nodes = {r["c"] async for r in await s.run(
            "MATCH (e:Entity) WHERE e.tenant_id IN $ts RETURN e.canonical_id AS c", ts=[a, b])}
    assert nodes == {str(env["shared_e"]), str(env["b_entity"])}
