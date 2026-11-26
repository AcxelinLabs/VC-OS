"""F01-T12 / TC-SEC-01 (F01-NR-10): a VC-firm RAG query never returns startup-sandbox chunks.

Real Postgres as ``svc_rag`` under RLS. The vector/BM25 stage is forced to return BOTH
tenants' chunk ids — i.e. it simulates a Qdrant/BM25 filter failure — and the response must
still contain only the caller's chunks, because content is always loaded from Postgres.
"""

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio
from sqlalchemy import text

from app.core.rag_service import RAGService
from app.core.reranker import Reranker
from shared.testing_guard import make_guard
from shared.db.session import make_tenant_sessionmaker, tenant_session
from shared.testing_tenancy import DB_URL, provisioned_admin, service_engine

pytestmark = pytest.mark.skipif(not DB_URL, reason="VCOS_TEST_DATABASE_URL not set")


@pytest_asyncio.fixture
async def world():
    admin = await provisioned_admin()
    suffix = uuid.uuid4().hex[:8]
    vc, sandbox = f"vc-{suffix}", f"startup-sandbox:{suffix}"
    chunks = {}
    async with admin.begin() as conn:
        await conn.execute(text("SET LOCAL session_replication_role = replica"))  # no parent raw_documents needed
        for tenant, words in ((vc, "VC fund market notes"), (sandbox, "Startup secret traction plan")):
            cid = uuid.uuid4()
            chunks[tenant] = str(cid)
            await conn.execute(text(
                "INSERT INTO document_chunks (id, tenant_id, document_id, chunk_index, chunk_type, text, "
                "metadata_json, doc_type, source_ref, sensitivity) VALUES (:id, :t, gen_random_uuid(), 0, "
                "'paragraph', :txt, '{}', 'report', 'upload', 'confidential')"),
                {"id": cid, "t": tenant, "txt": words})
    engine = service_engine("rag")
    try:
        yield make_tenant_sessionmaker(engine), vc, sandbox, chunks
    finally:
        await engine.dispose()
        async with admin.begin() as conn:
            await conn.execute(text("DELETE FROM document_chunks WHERE tenant_id = ANY(:t)"), {"t": [vc, sandbox]})
        await admin.dispose()


def _service(all_ids):
    service = RAGService(qdrant=MagicMock(), bm25=MagicMock(), embedder=MagicMock(), reranker=Reranker())
    service._retriever.retrieve = AsyncMock(return_value=[(cid, 0.5) for cid in all_ids])  # filter failure
    return service


@pytest.mark.asyncio
async def test_vc_query_never_returns_sandbox_chunks_even_if_the_index_leaks(world):
    factory, vc, sandbox, chunks = world
    service = _service(list(chunks.values()))
    async with tenant_session(vc, factory) as db:
        response = await service.retrieve(query="traction", tenant_id=vc, top_k=5, doc_types=[],
                                          sensitivity_levels=[], db=db, llm=make_guard(tenant=vc)[0])
    returned = {c.citation.chunk_id for c in response.chunks}
    assert returned == {chunks[vc]}
    assert all("Startup secret" not in c.text for c in response.chunks)


@pytest.mark.asyncio
async def test_sandbox_query_never_returns_vc_chunks(world):
    factory, vc, sandbox, chunks = world
    service = _service(list(chunks.values()))
    async with tenant_session(sandbox, factory) as db:
        response = await service.retrieve(query="market", tenant_id=sandbox, top_k=5, doc_types=[],
                                          sensitivity_levels=[], db=db, llm=make_guard(tenant=sandbox)[0])
    assert {c.citation.chunk_id for c in response.chunks} == {chunks[sandbox]}


@pytest.mark.asyncio
async def test_rls_alone_hides_sandbox_chunks_when_the_application_filter_is_wrong(world):
    """Even a query asking for the sandbox tenant explicitly returns nothing in a VC session."""
    factory, vc, sandbox, chunks = world
    async with tenant_session(vc, factory) as db:
        rows = (await db.execute(text("SELECT id FROM document_chunks WHERE tenant_id = :s"), {"s": sandbox})).all()
    assert rows == []
