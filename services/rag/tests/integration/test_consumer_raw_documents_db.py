"""F27-T04 + F01-T08: the RAG consumer on a real, migrated Postgres, connected as the
least-privilege role ``svc_rag`` with row-level security in force.

Needs VCOS_TEST_DATABASE_URL (superuser URL of a DB migrated to every service head, e.g.
tools/db/verify_migrations.ps1 -KeepContainer). The fixture provisions roles (idempotent)
with test-only passwords. Skipped otherwise.
"""

import json
import os
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from app.consumers.ingestion_consumer import IngestionConsumer, build_parsed_content, fetch_raw_document
from app.core.chunkers.table_chunker import TableChunker
from app.core.rag_service import select_chunking
from shared.db.provision import provision
from shared.db.roles import SERVICE_TABLES
from shared.db.session import make_tenant_sessionmaker, tenant_session
from shared.events.consumer import TenantEventConsumer
from shared.events.schemas import DeadLetterEvent

DB_URL = os.environ.get("VCOS_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="VCOS_TEST_DATABASE_URL not set")

TABLES = [[["Metric", "2025"], ["ARR", "1.2M"]]]
OWNER_PW = "owner_test_only"
SVC_PW = {s: f"{s.replace('-', '_')}_test_only" for s in SERVICE_TABLES}


@pytest_asyncio.fixture
async def env():
    admin = create_async_engine(DB_URL, hide_parameters=True)
    async with admin.begin() as conn:
        await provision(conn, OWNER_PW, SVC_PW)
    suffix = uuid.uuid4().hex[:8]
    tenant_a, tenant_b = f"rag-a-{suffix}", f"rag-b-{suffix}"
    doc_id = uuid.uuid4()
    async with admin.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO raw_documents (id, tenant_id, source_type, source_ref, s3_key, file_type, "
                "parsed_text, metadata_json, content_hash, status, doc_type, doc_type_confidence, "
                "classifier_version, sensitivity, structure_json) VALUES (:id, :t, 'file_upload', "
                "'upload', 'tenants/x/raw/x/model.xlsx', 'xlsx', 'Metric 2025 ARR 1.2M', '{}', :hash, "
                "'parsed', 'financial_model', 0.9, 'keywords-v1', 'confidential', CAST(:structure AS json))"
            ),
            {"id": doc_id, "t": tenant_a, "hash": uuid.uuid4().hex + uuid.uuid4().hex,
             "structure": json.dumps({"tables": TABLES})},
        )
    rag_engine = create_async_engine(make_url(DB_URL).set(username="svc_rag", password=SVC_PW["rag"]))
    try:
        yield SimpleNamespace(factory=make_tenant_sessionmaker(rag_engine), doc_id=doc_id, a=tenant_a, b=tenant_b)
    finally:
        await rag_engine.dispose()
        async with admin.begin() as conn:
            await conn.execute(text("DELETE FROM raw_documents WHERE id = :id"), {"id": doc_id})
        await admin.dispose()


def _event(doc_id, tenant):
    return {"tenant_id": tenant, "document_id": str(doc_id), "source_type": "file_upload",
            "source_ref": "upload", "s3_key": "tenants/x/raw/x/model.xlsx", "file_type": "xlsx"}


def _consumer(env, rag_service, publisher=None, **kw) -> IngestionConsumer:
    return IngestionConsumer(rag_service=rag_service, db_session_factory=env.factory,
                             publisher=publisher or MagicMock(), retry_backoff_seconds=0, **kw)


@pytest.mark.asyncio
async def test_query_runs_as_svc_rag_under_rls_and_returns_structure(env):
    async with tenant_session(env.a, env.factory) as db:
        row = await fetch_raw_document(db, SimpleNamespace(document_id=env.doc_id, tenant_id=env.a))
    assert row is not None
    doc_type, content = build_parsed_content(row)
    assert doc_type == "financial_model" and content["tables"] == TABLES
    chunker, _ = select_chunking(doc_type, content)
    assert isinstance(chunker, TableChunker)


@pytest.mark.asyncio
async def test_other_tenant_cannot_load_the_document(env):
    async with tenant_session(env.b, env.factory) as db:
        # even asking with tenant A's id in the WHERE clause: RLS binds the session to B
        row = (await db.execute(text("SELECT id FROM raw_documents WHERE id = :id"), {"id": env.doc_id})).first()
    assert row is None


@pytest.mark.asyncio
async def test_consumer_indexes_with_type_and_tables(env):
    rag_service = AsyncMock()
    outcome = await _consumer(env, rag_service).consumer.process(_event(env.doc_id, env.a), partition=0, offset=1)
    assert outcome == TenantEventConsumer.PROCESSED
    kwargs = rag_service.index_document.await_args.kwargs
    assert kwargs["doc_type"] == "financial_model"
    assert kwargs["tenant_id"] == env.a
    assert kwargs["parsed_content"]["tables"] == TABLES


@pytest.mark.asyncio
async def test_event_from_another_tenant_cannot_pull_the_document(env):
    rag_service = AsyncMock()
    outcome = await _consumer(env, rag_service).consumer.process(_event(env.doc_id, env.b))
    assert outcome == TenantEventConsumer.PROCESSED  # handled: document simply not visible
    rag_service.index_document.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("tenant", [None, "", "   "])
async def test_event_without_tenant_is_dead_lettered(env, tenant):
    rag_service, publisher = AsyncMock(), MagicMock()
    raw = _event(env.doc_id, tenant)
    if tenant is None:
        raw.pop("tenant_id")
    outcome = await _consumer(env, rag_service, publisher).consumer.process(raw, partition=0, offset=7)
    assert outcome == TenantEventConsumer.DEAD_LETTERED
    rag_service.index_document.assert_not_awaited()
    topic, dead = publisher.call_args.args
    assert topic == "vc.ingestion.deadletter" and isinstance(dead, DeadLetterEvent)
    assert dead.reason == "missing_tenant_id" and dead.offset == 7 and dead.tenant_id is None


@pytest.mark.asyncio
async def test_indexing_failure_is_retried_then_dead_lettered(env):
    rag_service, publisher = AsyncMock(), MagicMock()
    rag_service.index_document.side_effect = RuntimeError("qdrant down")
    consumer = _consumer(env, rag_service, publisher, max_attempts=3).consumer
    outcomes = [await consumer.process(_event(env.doc_id, env.a), partition=0, offset=3) for _ in range(3)]
    assert outcomes == [TenantEventConsumer.RETRY, TenantEventConsumer.RETRY, TenantEventConsumer.DEAD_LETTERED]
    dead = publisher.call_args.args[1]
    assert (dead.reason, dead.attempts, dead.error_type, dead.tenant_id) == ("processing_failed", 3, "RuntimeError", env.a)
