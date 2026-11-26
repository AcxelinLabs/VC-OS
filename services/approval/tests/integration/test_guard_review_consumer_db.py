"""F02-NR-03: a guard review request becomes ONE pending review item for the tenant.

Real Postgres as ``svc_approval`` under RLS, through the shared TenantEventConsumer.
"""

import uuid
from unittest.mock import MagicMock

import pytest
import pytest_asyncio
from sqlalchemy import text

from app.consumers.guard_review_consumer import build_guard_review_consumer
from shared.db.session import make_tenant_sessionmaker
from shared.events.consumer import TenantEventConsumer
from shared.testing_tenancy import DB_URL, provisioned_admin, service_engine

pytestmark = pytest.mark.skipif(not DB_URL, reason="VCOS_TEST_DATABASE_URL not set")


@pytest_asyncio.fixture
async def env():
    admin = await provisioned_admin()
    engine = service_engine("approval")
    tenant = f"vc-{uuid.uuid4().hex[:8]}"
    publisher = MagicMock()
    notes = []
    consumer = build_guard_review_consumer(session_factory=make_tenant_sessionmaker(engine), publisher=publisher,
                                           notify=lambda topic, event, key=None: notes.append((str(topic), event)))
    consumer.notes = notes
    try:
        yield consumer, admin, tenant, publisher
    finally:
        await engine.dispose()
        async with admin.begin() as conn:
            await conn.execute(text("DELETE FROM review_items WHERE tenant_id = :t"), {"t": tenant})
        await admin.dispose()


def _event(tenant, entity_id, **over):
    return {"tenant_id": tenant, "entity_type": "startup_score", "entity_id": str(entity_id),
            "purpose": "screening.score", "codes": ["injection:override_instructions"], "requested_by": "u1", **over}


async def _items(admin, tenant):
    async with admin.connect() as conn:
        return (await conn.execute(text(
            "SELECT entity_id, action_type, status, assigned_roles::text AS roles, description "
            "FROM review_items WHERE tenant_id = :t"), {"t": tenant})).all()


@pytest.mark.asyncio
async def test_review_request_creates_one_pending_item_even_if_redelivered(env):
    consumer, admin, tenant, _ = env
    entity_id = uuid.uuid4()
    assert await consumer.process(_event(tenant, entity_id)) == TenantEventConsumer.PROCESSED
    assert await consumer.process(_event(tenant, entity_id)) == TenantEventConsumer.PROCESSED  # redelivery
    items = await _items(admin, tenant)
    assert len(items) == 1
    item = items[0]
    assert (item.entity_id, item.action_type, item.status) == (entity_id, "guard_review", "pending")
    assert "partner" in item.roles and item.description == "Reason codes: injection:override_instructions"
    # F29-NR-10: the assigned roles are notified once each (same derived ids on redelivery)
    sent = [(t, e.kind, e.recipient_role, e.entity_id) for t, e in consumer.notes]
    assert sent == [("vc.notification.requested", "review_assigned", "partner", str(entity_id)),
                    ("vc.notification.requested", "review_assigned", "admin", str(entity_id))]
    assert "override" not in str([e.model_dump() for _, e in consumer.notes])      # no item text sent


@pytest.mark.asyncio
async def test_event_without_tenant_is_dead_lettered(env):
    consumer, admin, tenant, publisher = env
    raw = _event(tenant, uuid.uuid4())
    raw.pop("tenant_id")
    assert await consumer.process(raw) == TenantEventConsumer.DEAD_LETTERED
    assert publisher.call_args.args[0] == "vc.guard.deadletter"
    assert await _items(admin, tenant) == []
