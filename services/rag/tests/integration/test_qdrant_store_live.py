"""QdrantStore against a REAL Qdrant server (qdrant/qdrant:v1.20.0, tools/ci/test_stores.ps1).

Regression for two defects found by the F02-T08 end-to-end suite on 2026-11-19:
- ``search`` called ``AsyncQdrantClient.search``, which qdrant-client 1.20 does not have → every
  /v1/retrieve failed with AttributeError (unit tests mocked the client);
- results carried Qdrant POINT ids, while the retriever fuses them with BM25 CHUNK ids and loads
  chunks from Postgres by chunk id → dense hits matched nothing.

Needs VCOS_LIVE_TESTS=1 and VCOS_TEST_QDRANT (host:port).
"""

import math
import os
import uuid

import pytest

import app.core.qdrant_store as qdrant_module
from app.core.qdrant_store import QdrantStore
from app.models.document_chunk import DocumentChunk
from shared.testing_live import require_live


def _vector(seed: int) -> list[float]:
    raw = [math.sin(seed * (i + 1)) for i in range(qdrant_module.VECTOR_SIZE)]
    norm = math.sqrt(sum(v * v for v in raw))
    return [v / norm for v in raw]


def _chunk(tenant: str, doc: uuid.UUID, sensitivity: str = "confidential") -> DocumentChunk:
    return DocumentChunk(id=uuid.uuid4(), tenant_id=tenant, document_id=doc, chunk_index=0, chunk_type="paragraph",
                         text=f"text for {tenant}", metadata_json={}, qdrant_point_id=str(uuid.uuid4()),
                         doc_type="document", source_ref="test", sensitivity=sensitivity)


@pytest.fixture
async def store(monkeypatch):
    require_live("VCOS_TEST_QDRANT")
    host, port = os.environ["VCOS_TEST_QDRANT"].rsplit(":", 1)
    monkeypatch.setattr(qdrant_module, "COLLECTION", f"vc_documents_test_{uuid.uuid4().hex[:8]}")
    s = QdrantStore(host=host, port=int(port))
    await s.ensure_collection()
    try:
        yield s
    finally:
        await s._get_client().delete_collection(qdrant_module.COLLECTION)
        await s.close()


async def test_search_returns_chunk_ids_of_the_callers_tenant_only(store):
    doc_a, doc_b = uuid.uuid4(), uuid.uuid4()
    a1, a2 = _chunk("tenant-a", doc_a), _chunk("tenant-a", doc_a, sensitivity="public")
    b1 = _chunk("tenant-b", doc_b)
    await store.upsert_chunks([a1, a2, b1], [_vector(1), _vector(2), _vector(1)])   # b1 = a1's vector

    hits = await store.search(_vector(1), tenant_id="tenant-a", top_k=10)
    ids = [cid for cid, _ in hits]
    assert ids[0] == str(a1.id)                                  # chunk id, not a1.qdrant_point_id
    assert set(ids) == {str(a1.id), str(a2.id)}                  # tenant-b's identical vector is excluded
    assert str(b1.id) not in ids and a1.qdrant_point_id not in ids
    assert hits[0][1] == pytest.approx(1.0, abs=1e-4)

    public = await store.search(_vector(1), tenant_id="tenant-a", top_k=10, sensitivity_levels=["public"])
    assert [cid for cid, _ in public] == [str(a2.id)]


async def test_delete_document_removes_only_that_tenants_document(store):
    doc = uuid.uuid4()
    mine, theirs = _chunk("tenant-a", doc), _chunk("tenant-b", doc)          # same document id, two tenants
    await store.upsert_chunks([mine, theirs], [_vector(3), _vector(3)])
    await store.delete_document("tenant-a", str(doc))
    assert await store.search(_vector(3), tenant_id="tenant-a") == []
    assert [cid for cid, _ in await store.search(_vector(3), tenant_id="tenant-b")] == [str(theirs.id)]


async def test_a_collection_built_with_another_embedding_size_is_refused(monkeypatch):
    """F19-NR-12: changing the catalog embedding model without re-indexing must not start."""
    from qdrant_client.models import Distance, VectorParams

    require_live("VCOS_TEST_QDRANT")
    host, port = os.environ["VCOS_TEST_QDRANT"].rsplit(":", 1)
    name = f"vc_documents_test_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(qdrant_module, "COLLECTION", name)
    s = QdrantStore(host=host, port=int(port))
    client = s._get_client()
    await client.create_collection(name, vectors_config=VectorParams(size=384, distance=Distance.COSINE))
    try:
        with pytest.raises(qdrant_module.ReindexRequired, match="384-dimension"):
            await s.ensure_collection()
        monkeypatch.setattr(qdrant_module, "VECTOR_SIZE", 384)      # matching size: accepted
        await s.ensure_collection()
    finally:
        await client.delete_collection(name)
        await s.close()
