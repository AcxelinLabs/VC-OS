"""F29-NR-16: citations whose source document was deleted under retention are marked in the tenant's
current memos — real Postgres as svc_memo under RLS; other documents, other tenants untouched."""

import json
import uuid
from unittest.mock import MagicMock

import pytest
import pytest_asyncio
from sqlalchemy import text

from app.consumers.document_deleted_consumer import build_document_deleted_consumer, mark_deleted_source
from app.core.citation_builder import CitationBuilder
from shared.db.session import make_tenant_sessionmaker
from shared.events.consumer import TenantEventConsumer
from shared.testing_tenancy import DB_URL, provisioned_admin, service_engine

pytestmark = pytest.mark.skipif(not DB_URL, reason="VCOS_TEST_DATABASE_URL not set")


def _cite(doc, claim="Acme raised a seed round."):
    return {"claim": claim, "source_document": "deck.pdf", "source_chunk_id": str(uuid.uuid4()), "page_number": 2,
            "confidence": 0.9, "source_document_id": doc, "source_deleted": False}


@pytest_asyncio.fixture
async def env():
    admin = await provisioned_admin()
    engine = service_engine("memo")
    a, b = f"vc-{uuid.uuid4().hex[:8]}", f"vc-{uuid.uuid4().hex[:8]}"
    gone, kept = str(uuid.uuid4()), str(uuid.uuid4())
    memos = {}
    for key, tenant, sections in (
            ("a", a, {"overview": {"content": "x [1] [2]", "citations": [_cite(gone), _cite(kept)]},
                      "team": {"content": "y [1]", "citations": [_cite(None)]}}),
            ("b", b, {"overview": {"content": "x [1]", "citations": [_cite(gone)]}})):
        memos[key] = uuid.uuid4()
        async with admin.begin() as conn:
            await conn.execute(text(
                "INSERT INTO memos (id, tenant_id, startup_id, title, status, sections_json, generated_by, current_version) "
                "VALUES (:id, :t, :s, 'Memo', 'draft', CAST(:j AS json), 'u1', 1)"),
                {"id": memos[key], "t": tenant, "s": uuid.uuid4(), "j": json.dumps(sections)})
    consumer = build_document_deleted_consumer(session_factory=make_tenant_sessionmaker(engine), publisher=MagicMock())
    try:
        yield dict(consumer=consumer, admin=admin, a=a, b=b, gone=gone, kept=kept, memos=memos)
    finally:
        await engine.dispose()
        async with admin.begin() as conn:
            await conn.execute(text("DELETE FROM memos WHERE tenant_id IN (:a, :b)"), {"a": a, "b": b})
        await admin.dispose()


async def _citations(env, key):
    async with env["admin"].connect() as conn:
        sections = (await conn.execute(text("SELECT sections_json FROM memos WHERE id = :id"),
                                       {"id": env["memos"][key]})).scalar()
    return {(c["source_document_id"], c["source_deleted"]) for s in sections.values() for c in s["citations"]}


@pytest.mark.asyncio
async def test_only_the_tenants_citations_of_the_deleted_document_are_marked(env):
    event = {"tenant_id": env["a"], "document_id": env["gone"], "reason": "retention"}
    assert await env["consumer"].process(event) == TenantEventConsumer.PROCESSED
    assert await env["consumer"].process(event) == TenantEventConsumer.PROCESSED      # idempotent
    assert await _citations(env, "a") == {(env["gone"], True), (env["kept"], False), (None, False)}
    assert await _citations(env, "b") == {(env["gone"], False)}                       # another tenant: untouched


def test_new_citations_carry_their_document_id():
    chunk = {"chunk_id": "c1", "document_id": "doc-1", "document_name": "deck.pdf", "page_number": 3,
             "text": "Acme raised a 2 million dollar seed round in 2024."}
    _, citations, _ = CitationBuilder().ground("Acme raised a 2 million dollar seed round in 2024.", [chunk])
    assert citations and citations[0].source_document_id == "doc-1" and citations[0].source_deleted is False
    marked, n = mark_deleted_source({"s": {"citations": [CitationBuilder.citation_to_dict(citations[0])]}}, "doc-1")
    assert n == 1 and marked["s"]["citations"][0]["source_deleted"] is True
