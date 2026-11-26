"""F30-T14 in RAG on real stores: Postgres as svc_rag (RLS) and a real Qdrant collection.

* when version 2 of a document is indexed, version 1's chunks are KEPT but marked superseded in
  Postgres and Qdrant and dropped from the keyword index — retrieval sees only version 2;
* the database refuses changing or deleting a startup workspace's chunks from the service role;
  marking them superseded is allowed; the tenant-erasure role can still delete them.
"""

import math
import os
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

import app.core.qdrant_store as qdrant_module
from app.consumers.ingestion_consumer import IngestionConsumer
from app.core.bm25_index import BM25Index
from app.core.qdrant_store import QdrantStore
from app.core.rag_service import RAGService
from app.models.document_chunk import DocumentChunk
from shared.db.session import make_tenant_sessionmaker, tenant_session
from shared.testing_live import require_live
from shared.testing_tenancy import eraser_engine, provisioned_admin, service_engine


def _vector(seed: int) -> list[float]:
    raw = [math.sin(seed * (i + 1)) for i in range(qdrant_module.VECTOR_SIZE)]
    norm = math.sqrt(sum(v * v for v in raw))
    return [v / norm for v in raw]


@pytest_asyncio.fixture
async def env(monkeypatch):
    require_live("VCOS_TEST_DATABASE_URL", "VCOS_TEST_QDRANT")
    host, port = os.environ["VCOS_TEST_QDRANT"].rsplit(":", 1)
    monkeypatch.setattr(qdrant_module, "COLLECTION", f"vc_documents_test_{uuid.uuid4().hex[:8]}")
    store = QdrantStore(host=host, port=int(port))
    await store.ensure_collection()
    admin = await provisioned_admin()
    engine = service_engine("rag")
    tenant = f"startup-sandbox:{uuid.uuid4().hex[:8]}"
    v1, v2 = uuid.uuid4(), uuid.uuid4()
    chunks = [DocumentChunk(id=uuid.uuid4(), tenant_id=tenant, document_id=doc, chunk_index=i, chunk_type="paragraph",
                            text=body, metadata_json={}, qdrant_point_id=str(uuid.uuid4()), doc_type="pitch_deck",
                            source_ref="deck.txt", sensitivity="confidential")
              for doc, i, body in ((v1, 0, "Helios Grid ARR 1.2M seed round"), (v2, 0, "Helios Grid ARR 1.6M seed round"))]
    async with admin.begin() as conn:
        for c in chunks:
            await conn.execute(text(
                "INSERT INTO document_chunks (id, tenant_id, document_id, chunk_index, chunk_type, text, metadata_json, "
                "qdrant_point_id, doc_type, source_ref, sensitivity) VALUES (:id, :t, :d, :i, 'paragraph', :x, '{}', :q, "
                "'pitch_deck', 'deck.txt', 'confidential')"),
                {"id": c.id, "t": tenant, "d": c.document_id, "i": c.chunk_index, "x": c.text, "q": c.qdrant_point_id})
    await store.upsert_chunks(chunks, [_vector(1), _vector(1)])          # same vector: both would match
    bm25 = BM25Index()
    bm25.build(tenant, [(str(c.id), c.text) for c in chunks])
    rag = RAGService(qdrant=store, bm25=bm25, embedder=None, reranker=None)
    try:
        yield dict(store=store, admin=admin, engine=engine, tenant=tenant, v1=v1, v2=v2, chunks=chunks, rag=rag,
                   bm25=bm25)
    finally:
        await store._get_client().delete_collection(qdrant_module.COLLECTION)
        await store.close()
        await engine.dispose()
        async with admin.begin() as conn:      # superuser cleanup is allowed by the trigger
            await conn.execute(text("DELETE FROM document_chunks WHERE tenant_id = :t"), {"t": tenant})
        await admin.dispose()


@pytest.mark.asyncio
async def test_indexing_version_2_supersedes_version_1_but_keeps_it(env):
    t, v1, v2 = env["tenant"], env["v1"], env["v2"]
    real_supersede = env["rag"].supersede_document
    rag = SimpleNamespace(index_document=AsyncMock(return_value=[]), supersede_document=real_supersede)
    consumer = IngestionConsumer(rag_service=rag, db_session_factory=make_tenant_sessionmaker(env["engine"]))
    event = SimpleNamespace(document_id=v2, tenant_id=t, source_ref="deck.txt")
    row = SimpleNamespace(doc_type="pitch_deck", parsed_text="Helios Grid ARR 1.6M", metadata_json={},
                          structure_json=None, sensitivity="confidential", previous_version_id=v1)
    import app.consumers.ingestion_consumer as consumer_module

    async def _fetch(db, ev):
        return row

    original, consumer_module.fetch_raw_document = consumer_module.fetch_raw_document, _fetch
    try:
        async with tenant_session(t, make_tenant_sessionmaker(env["engine"])) as db:
            await consumer.handle(event, db)
        async with tenant_session(t, make_tenant_sessionmaker(env["engine"])) as db:   # idempotent
            assert await real_supersede(document_id=str(v1), tenant_id=t, db=db) == 0
    finally:
        consumer_module.fetch_raw_document = original

    async with env["admin"].connect() as conn:
        rows = {r.document_id: r.superseded_at for r in (await conn.execute(text(
            "SELECT document_id, superseded_at FROM document_chunks WHERE tenant_id = :t"), {"t": t})).all()}
    assert rows[v1] is not None and rows[v2] is None                       # v1 kept, marked
    hits = await env["store"].search(_vector(1), tenant_id=t, top_k=10)
    assert {h for h, _ in hits} == {str(env["chunks"][1].id)}              # Qdrant: only v2
    assert {cid for cid, _ in env["bm25"].search(t, "Helios Grid ARR seed", top_k=10)} == {str(env["chunks"][1].id)}


@pytest.mark.asyncio
async def test_the_database_refuses_changing_or_deleting_startup_chunks(env):
    t, v1 = env["tenant"], env["v1"]
    factory = make_tenant_sessionmaker(env["engine"])
    for statement in ("UPDATE document_chunks SET text = 'rewritten' WHERE document_id = :d",
                      "UPDATE document_chunks SET document_id = gen_random_uuid() WHERE document_id = :d",
                      "DELETE FROM document_chunks WHERE document_id = :d"):
        with pytest.raises(DBAPIError) as err:
            async with tenant_session(t, factory) as db:
                await db.execute(text(statement), {"d": v1})
        assert "startup workspace documents cannot be" in str(err.value.orig)
    async with tenant_session(t, factory) as db:
        await db.execute(text("UPDATE document_chunks SET superseded_at = now() WHERE document_id = :d"), {"d": v1})
    eraser = eraser_engine()
    try:
        async with eraser.begin() as conn:                                 # whole-tenant erasure still works
            await conn.execute(text("SELECT set_config('app.current_tenant', :t, true)"), {"t": t})
            deleted = (await conn.execute(text("DELETE FROM document_chunks WHERE tenant_id = :t"), {"t": t})).rowcount
        assert deleted == 2
    finally:
        await eraser.dispose()
