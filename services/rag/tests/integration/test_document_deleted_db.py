"""F29-NR-16: a deleted document's chunks, vectors, BM25 entries and embedding-cache entries are
removed — real Postgres (svc_rag, RLS), real Qdrant, real Redis; another document and another
tenant are untouched. Needs VCOS_TEST_DATABASE_URL, VCOS_TEST_QDRANT, VCOS_TEST_REDIS.
"""

import math
import os
import uuid
from unittest.mock import MagicMock

import pytest
import pytest_asyncio
import redis.asyncio as aioredis
from sqlalchemy import text

import app.core.qdrant_store as qdrant_module
from app.consumers.document_deleted_consumer import build_document_deleted_consumer
from app.core.bm25_index import BM25Index
from app.core.embedder import _text_cache_key
from app.core.qdrant_store import QdrantStore
from app.models.document_chunk import DocumentChunk
from shared.db.session import make_tenant_sessionmaker
from shared.events.consumer import TenantEventConsumer
from shared.testing_live import require_live
from shared.testing_tenancy import provisioned_admin, service_engine


def _vector(seed: int) -> list[float]:
    raw = [math.sin(seed * (i + 1)) for i in range(qdrant_module.VECTOR_SIZE)]
    norm = math.sqrt(sum(v * v for v in raw))
    return [v / norm for v in raw]


@pytest_asyncio.fixture
async def env(monkeypatch):
    require_live("VCOS_TEST_DATABASE_URL", "VCOS_TEST_QDRANT", "VCOS_TEST_REDIS")
    host, port = os.environ["VCOS_TEST_QDRANT"].rsplit(":", 1)
    monkeypatch.setattr(qdrant_module, "COLLECTION", f"vc_documents_test_{uuid.uuid4().hex[:8]}")
    store = QdrantStore(host=host, port=int(port))
    await store.ensure_collection()
    redis = aioredis.from_url(os.environ["VCOS_TEST_REDIS"])
    admin = await provisioned_admin()
    engine = service_engine("rag")
    a, b = f"vc-{uuid.uuid4().hex[:8]}", f"vc-{uuid.uuid4().hex[:8]}"
    gone, kept, other = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    chunks = []
    for i, (tenant, doc, body) in enumerate(((a, gone, "Acme raised a seed round"), (a, gone, "Acme hired a CFO"),
                                             (a, kept, "Beta grew revenue"), (b, other, "Acme raised a seed round"))):
        chunks.append(DocumentChunk(id=uuid.uuid4(), tenant_id=tenant, document_id=doc, chunk_index=i,
                                    chunk_type="paragraph", text=body, metadata_json={}, qdrant_point_id=str(uuid.uuid4()),
                                    doc_type="document", source_ref="test", sensitivity="confidential"))
    async with admin.begin() as conn:
        for c in chunks:
            await conn.execute(text(
                "INSERT INTO document_chunks (id, tenant_id, document_id, chunk_index, chunk_type, text, metadata_json, "
                "qdrant_point_id, doc_type, source_ref, sensitivity) VALUES (:id, :t, :d, :i, 'paragraph', :x, '{}', :q, "
                "'document', 'test', 'confidential')"),
                {"id": c.id, "t": c.tenant_id, "d": c.document_id, "i": c.chunk_index, "x": c.text, "q": c.qdrant_point_id})
    await store.upsert_chunks(chunks, [_vector(i + 1) for i in range(len(chunks))])
    for c in chunks:
        await redis.set(_text_cache_key(c.tenant_id, c.text), b"[0.1]")
    bm25 = BM25Index()
    bm25.build(a, [(str(c.id), c.text) for c in chunks if c.tenant_id == a])
    bm25.build(b, [(str(c.id), c.text) for c in chunks if c.tenant_id == b])

    async def redis_factory():
        return aioredis.from_url(os.environ["VCOS_TEST_REDIS"])

    consumer = build_document_deleted_consumer(bm25, QdrantStore(host=host, port=int(port)),
                                               redis_factory=redis_factory,
                                               session_factory=make_tenant_sessionmaker(engine), publisher=MagicMock())
    try:
        yield dict(consumer=consumer, store=store, redis=redis, admin=admin, bm25=bm25, chunks=chunks,
                   a=a, b=b, gone=gone, kept=kept)
    finally:
        await consumer.cleanup()
        await store._get_client().delete_collection(qdrant_module.COLLECTION)
        await store.close()
        for c in chunks:
            await redis.delete(_text_cache_key(c.tenant_id, c.text))
        await redis.aclose()
        await engine.dispose()
        async with admin.begin() as conn:
            await conn.execute(text("DELETE FROM document_chunks WHERE tenant_id IN (:a, :b)"), {"a": a, "b": b})
        await admin.dispose()


@pytest.mark.asyncio
async def test_everything_derived_from_the_document_is_removed_and_nothing_else(env):
    a, b, chunks = env["a"], env["b"], env["chunks"]
    event = {"tenant_id": a, "document_id": str(env["gone"]), "reason": "retention"}
    assert await env["consumer"].process(event) == TenantEventConsumer.PROCESSED
    assert await env["consumer"].process(event) == TenantEventConsumer.PROCESSED       # redelivery: idempotent

    async with env["admin"].connect() as conn:
        left = {r.text for r in (await conn.execute(text(
            "SELECT text FROM document_chunks WHERE tenant_id IN (:a, :b)"), {"a": a, "b": b})).all()}
    assert left == {"Beta grew revenue", "Acme raised a seed round"}                    # a's kept doc + b's doc
    hits_a = {cid for cid, _ in await env["store"].search(_vector(1), tenant_id=a, top_k=10)}
    assert hits_a == {str(chunks[2].id)}                                                 # only the kept document
    assert {cid for cid, _ in await env["store"].search(_vector(4), tenant_id=b, top_k=10)} == {str(chunks[3].id)}
    assert env["bm25"]._chunk_ids[a] == [str(chunks[2].id)]                            # BM25: removed from a only
    assert env["bm25"]._chunk_ids[b] == [str(chunks[3].id)]
    exists = [await env["redis"].exists(_text_cache_key(c.tenant_id, c.text)) for c in chunks]
    assert exists == [0, 0, 1, 1]                                                       # b's same text keeps its key
