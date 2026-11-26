"""F01-T11: RAG drops an erased tenant's in-memory BM25 index (and only that tenant's)."""

import uuid
from unittest.mock import MagicMock

import pytest

from app.consumers.tenant_erasure_consumer import build_erasure_consumer
from app.core.bm25_index import BM25Index
from shared.events.consumer import TenantEventConsumer


class _NoDb:
    """Stand-in session factory: the erasure handler never touches the database."""

    def __call__(self):
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    info: dict = {}

    async def commit(self):
        return None

    async def rollback(self):
        return None


def _index():
    bm25 = BM25Index()
    bm25.build("startup-sandbox:1", [("c1", "secret traction plan"), ("c2", "burn rate")])
    bm25.build("vc-a", [("c3", "market notes")])
    return bm25


def test_drop_tenant_forgets_only_that_tenant():
    bm25 = _index()
    assert bm25.drop_tenant("startup-sandbox:1") == 2
    assert bm25.search("startup-sandbox:1", "traction") == []
    assert bm25.search("vc-a", "market")[0][0] == "c3"
    assert bm25.drop_tenant("startup-sandbox:1") == 0  # idempotent


@pytest.mark.asyncio
async def test_erasure_event_drops_the_index():
    bm25 = _index()
    consumer = build_erasure_consumer(bm25, session_factory=_NoDb(), publisher=MagicMock())
    outcome = await consumer.process({"tenant_id": "startup-sandbox:1", "erasure_id": str(uuid.uuid4())})
    assert outcome == TenantEventConsumer.PROCESSED
    assert bm25.search("startup-sandbox:1", "traction") == []
    assert bm25.search("vc-a", "market") != []


@pytest.mark.asyncio
async def test_event_without_tenant_is_dead_lettered_and_drops_nothing():
    bm25, publisher = _index(), MagicMock()
    consumer = build_erasure_consumer(bm25, session_factory=_NoDb(), publisher=publisher)
    outcome = await consumer.process({"erasure_id": str(uuid.uuid4())})
    assert outcome == TenantEventConsumer.DEAD_LETTERED
    assert publisher.call_args.args[0] == "vc.tenant.deadletter"
    assert bm25.search("startup-sandbox:1", "traction") != []
