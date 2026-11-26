"""F01-T08: entity consumer on a real Postgres as ``svc_entity`` with RLS in force.

The entity-resolution pipeline itself (Neo4j, Ollama) is replaced by a mock; what is under
test is that the consumer reads the document through a session bound to the event's
tenant and hands that same session to the pipeline. Needs VCOS_TEST_DATABASE_URL.
"""

import os
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from app.consumers.ingestion_consumer import build_consumer
from shared.db.provision import provision
from shared.db.roles import SERVICE_TABLES
from shared.db.session import make_tenant_sessionmaker
from shared.events.consumer import TenantEventConsumer

DB_URL = os.environ.get("VCOS_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="VCOS_TEST_DATABASE_URL not set")
OWNER_PW = "owner_test_only"
SVC_PW = {s: f"{s.replace('-', '_')}_test_only" for s in SERVICE_TABLES}


@pytest_asyncio.fixture
async def env():
    admin = create_async_engine(DB_URL, hide_parameters=True)
    async with admin.begin() as conn:
        await provision(conn, OWNER_PW, SVC_PW)
    suffix = uuid.uuid4().hex[:8]
    tenant_a, tenant_b, doc_id = f"ent-a-{suffix}", f"ent-b-{suffix}", uuid.uuid4()
    async with admin.begin() as conn:
        await conn.execute(text(
            "INSERT INTO raw_documents (id, tenant_id, source_type, source_ref, s3_key, file_type, parsed_text, "
            "metadata_json, content_hash, status) VALUES (:id, :t, 'file_upload', 'upload', 'k', 'pdf', "
            "'Acme Corp raised a seed round', '{}', :h, 'parsed')"),
            {"id": doc_id, "t": tenant_a, "h": uuid.uuid4().hex * 2})
    engine = create_async_engine(make_url(DB_URL).set(username="svc_entity", password=SVC_PW["entity"]))
    try:
        yield SimpleNamespace(factory=make_tenant_sessionmaker(engine), doc_id=doc_id, a=tenant_a, b=tenant_b)
    finally:
        await engine.dispose()
        async with admin.begin() as conn:
            await conn.execute(text("DELETE FROM raw_documents WHERE id = :id"), {"id": doc_id})
        await admin.dispose()


def _event(doc_id, tenant):
    return {"tenant_id": tenant, "document_id": str(doc_id), "source_type": "file_upload",
            "source_ref": "upload", "s3_key": "k", "file_type": "pdf"}


def _consumer(env, service, publisher=None):
    return build_consumer(service, session_factory=env.factory, publisher=publisher or MagicMock(),
                          retry_backoff_seconds=0)


@pytest.mark.asyncio
async def test_pipeline_gets_the_tenants_text_and_a_tenant_bound_session(env):
    seen = {}

    async def process_document(*, document_id, tenant_id, text: str, db, llm):
        seen["text"], seen["tenant"], seen["guard_tenant"] = text, tenant_id, llm.tenant_id
        seen["bound"] = (await db.execute(
            __import__("sqlalchemy").text("SELECT current_setting('app.current_tenant', true)"))).scalar()

    service = SimpleNamespace(process_document=process_document)
    assert await _consumer(env, service).process(_event(env.doc_id, env.a)) == TenantEventConsumer.PROCESSED
    assert seen == {"text": "Acme Corp raised a seed round", "tenant": env.a, "guard_tenant": env.a, "bound": env.a}


@pytest.mark.asyncio
async def test_other_tenants_event_cannot_read_the_document(env):
    service = SimpleNamespace(process_document=AsyncMock())
    assert await _consumer(env, service).process(_event(env.doc_id, env.b)) == TenantEventConsumer.PROCESSED
    service.process_document.assert_not_awaited()


@pytest.mark.asyncio
async def test_missing_tenant_is_dead_lettered(env):
    service, publisher = SimpleNamespace(process_document=AsyncMock()), MagicMock()
    raw = _event(env.doc_id, None)
    raw.pop("tenant_id")
    assert await _consumer(env, service, publisher).process(raw) == TenantEventConsumer.DEAD_LETTERED
    service.process_document.assert_not_awaited()
    assert publisher.call_args.args[1].reason == "missing_tenant_id"


@pytest.mark.asyncio
async def test_the_tenants_ai_policy_reaches_the_guard(env):
    """F29-NR-07: a tenant's self_hosted_only setting (IAM tenant_settings, read under RLS as
    svc_entity) is applied to the consumer's guard; another tenant's setting never is."""
    from shared.tenancy.ai_policy import clear_cache
    from shared.testing_tenancy import provisioned_admin

    admin = await provisioned_admin()
    async with admin.begin() as conn:
        await conn.execute(text(
            "INSERT INTO tenant_settings (id, tenant_id, ai_policy, web_research_enabled, version, updated_by) "
            "VALUES (gen_random_uuid(), :t, 'self_hosted_only', true, 1, 'test')"), {"t": env.b})
    seen = []

    async def process_document(*, document_id, tenant_id, text: str, db, llm):
        seen.append((tenant_id, llm.ctx.tenant_ai_policy))

    try:
        clear_cache()
        service = SimpleNamespace(process_document=process_document)
        assert await _consumer(env, service).process(_event(env.doc_id, env.a)) == TenantEventConsumer.PROCESSED
        async with admin.begin() as conn:     # same document id for tenant b (its own row)
            await conn.execute(text(
                "INSERT INTO raw_documents (id, tenant_id, source_type, source_ref, s3_key, file_type, parsed_text, "
                "metadata_json, content_hash, status) VALUES (:id, :t, 'file_upload', 'upload', 'k', 'pdf', "
                "'Beta Corp notes', '{}', :h, 'parsed')"), {"id": uuid.uuid4(), "t": env.b, "h": uuid.uuid4().hex * 2})
            doc_b = (await conn.execute(text("SELECT id FROM raw_documents WHERE tenant_id = :t"), {"t": env.b})).scalar()
        assert await _consumer(env, service).process(_event(doc_b, env.b)) == TenantEventConsumer.PROCESSED
        assert seen == [(env.a, "default"), (env.b, "self_hosted_only")]
    finally:
        async with admin.begin() as conn:
            await conn.execute(text("DELETE FROM tenant_settings WHERE tenant_id = :t"), {"t": env.b})
            await conn.execute(text("DELETE FROM raw_documents WHERE tenant_id = :t"), {"t": env.b})
        await admin.dispose()
        clear_cache()
