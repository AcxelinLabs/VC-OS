"""F07 approval side on real stores: Postgres as ``svc_approval`` (RLS) and a real Kafka broker.

* a memo approval request becomes ONE pending ``publish_memo`` item for partners/admins (redelivery
  and the same version do not add a second one), reviewers are notified with a fixed kind;
* users cannot create ``publish_memo`` items (F07-NR-09);
* an analyst cannot decide it (TC-GAP-D2-03: 403, item unchanged);
* a partner's decision is published on ``vc.approval.decided`` with the item's version and the
  comment (the memo service applies it — its own DB test and the UI e2e test).

Needs VCOS_LIVE_TESTS=1, VCOS_TEST_DATABASE_URL, VCOS_TEST_KAFKA_BOOTSTRAP.
"""

import json
import os
import uuid

import httpx
import pytest
from fastapi import Request
from kafka import KafkaAdminClient, KafkaConsumer, TopicPartition
from kafka.admin import NewTopic
from sqlalchemy import text

import app.api.queue as queue_api
from app.consumers.approval_request_consumer import build_approval_request_consumer
from app.main import create_app
from shared.auth.middleware import CurrentUser, get_current_user
from shared.db.session import make_tenant_sessionmaker
from shared.events.consumer import TenantEventConsumer
from shared.events.producer import KafkaProducer
from shared.events.topics import KafkaTopic
from shared.testing_live import require_live
from shared.testing_tenancy import bind_app, provisioned_admin, service_engine

DECIDED = str(KafkaTopic.APPROVAL_DECIDED)


def _bootstrap():
    return os.environ["VCOS_TEST_KAFKA_BOOTSTRAP"]


def _ensure_topic():
    admin = KafkaAdminClient(bootstrap_servers=_bootstrap())
    try:
        if DECIDED not in set(admin.list_topics()):
            admin.create_topics([NewTopic(DECIDED, num_partitions=1, replication_factor=1)])
    finally:
        admin.close()


def _end():
    c = KafkaConsumer(bootstrap_servers=_bootstrap())
    try:
        tp = TopicPartition(DECIDED, 0)
        c.partitions_for_topic(DECIDED)
        return c.end_offsets([tp])[tp]
    finally:
        c.close()


def _since(start):
    c = KafkaConsumer(bootstrap_servers=_bootstrap(), consumer_timeout_ms=5000, value_deserializer=json.loads)
    try:
        tp = TopicPartition(DECIDED, 0)
        c.assign([tp])
        c.seek(tp, start)
        return [m.value for m in c]
    finally:
        c.close()


@pytest.fixture
async def env(monkeypatch):
    require_live("VCOS_TEST_DATABASE_URL", "VCOS_TEST_KAFKA_BOOTSTRAP")
    monkeypatch.setenv("KAFKA_BOOTSTRAP_SERVERS", _bootstrap())
    _ensure_topic()
    producer = KafkaProducer()
    monkeypatch.setattr(queue_api, "_publisher", lambda: producer.publish)
    admin = await provisioned_admin()
    engine = service_engine("approval")
    tenant = f"qa-{uuid.uuid4().hex[:8]}"
    notes = []
    consumer = build_approval_request_consumer(session_factory=make_tenant_sessionmaker(engine),
                                               publisher=producer.publish, retry_backoff_seconds=0,
                                               notify=lambda topic, event, key=None: notes.append((str(topic), event)))
    try:
        yield {"tenant": tenant, "admin": admin, "engine": engine, "consumer": consumer, "notes": notes}
    finally:
        producer.close()
        await engine.dispose()
        async with admin.begin() as conn:
            await conn.execute(text("DELETE FROM decisions WHERE tenant_id = :t"), {"t": tenant})
            await conn.execute(text("DELETE FROM review_items WHERE tenant_id = :t"), {"t": tenant})
        await admin.dispose()


def _request(tenant, memo_id, version=1, **over):
    return {"tenant_id": tenant, "entity_type": "memo", "entity_id": str(memo_id), "action_type": "publish_memo",
            "entity_version": version, "title": "Investment memo: Helios Grid", "requested_by": "analyst-1",
            "review_required": True, "codes": ["grounding:unsupported_claims"], **over}


async def _items(env):
    async with env["admin"].connect() as conn:
        return (await conn.execute(text(
            "SELECT id, entity_id, action_type, status, priority, title, description, "
            "assigned_roles::text AS roles, context_json::text AS ctx, requested_by "
            "FROM review_items WHERE tenant_id = :t ORDER BY created_at"), {"t": env["tenant"]})).all()


def _client(env, roles, sub="user-x"):
    app = create_app()
    bind_app(app, env["engine"])

    async def _user(request: Request):
        return CurrentUser(sub=sub, tenant_id=env["tenant"], email="u@example.com", roles=roles, name="u")

    app.dependency_overrides[get_current_user] = _user
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t")


@pytest.mark.asyncio
async def test_memo_request_becomes_one_partner_item_and_only_a_partner_decides(env):
    memo_id = uuid.uuid4()
    raw = _request(env["tenant"], memo_id)
    assert await env["consumer"].process(raw) == TenantEventConsumer.PROCESSED
    assert await env["consumer"].process(raw) == TenantEventConsumer.PROCESSED            # redelivery
    assert await env["consumer"].process({**raw, "event_id": str(uuid.uuid4())}) == TenantEventConsumer.PROCESSED
    (item,) = await _items(env)
    assert (item.entity_id, item.action_type, item.status, item.priority) == (memo_id, "publish_memo", "pending", 2)
    assert item.title == "Approve memo: Investment memo: Helios Grid" and item.requested_by == "analyst-1"
    assert "partner" in item.roles and "admin" in item.roles and "analyst" not in item.roles
    assert json.loads(item.ctx)["version"] == 1
    assert "grounding:unsupported_claims" in item.description
    assert [(n.kind, n.recipient_role) for _, n in env["notes"]] == [("review_assigned", "partner"),
                                                                       ("review_assigned", "admin")]

    # TC-GAP-D2-03: an analyst cannot approve → 403, nothing published, item still pending
    start = _end()
    async with _client(env, ["analyst"]) as c:
        r = await c.post(f"/v1/queue/{item.id}/approve", json={"comment": "ok"})
    assert r.status_code == 403
    assert (await _items(env))[0].status == "pending"

    # a partner rejects with a reason → event carries version and comment
    async with _client(env, ["partner"], sub="partner-7") as c:
        r = await c.post(f"/v1/queue/{item.id}/reject", json={"comment": "Add the cap table."})
    assert r.status_code == 200, r.text
    mine = [e for e in _since(start) if e.get("tenant_id") == env["tenant"]]
    assert len(mine) == 1
    e = mine[0]
    assert (e["entity_type"], e["action_type"], e["decision"], e["entity_version"], e["comment"]) == (
        "memo", "publish_memo", "rejected", 1, "Add the cap table.")
    assert e["entity_id"] == str(memo_id) and e["decided_by"] == "partner-7"

    # resubmission of version 2 after the rejection → a new pending item
    assert await env["consumer"].process(_request(env["tenant"], memo_id, version=2)) == TenantEventConsumer.PROCESSED
    statuses = [(i.status, json.loads(i.ctx)["version"]) for i in await _items(env)]
    assert statuses == [("rejected", 1), ("pending", 2)]


@pytest.mark.asyncio
async def test_users_cannot_create_memo_approval_items(env):
    async with _client(env, ["admin", "partner", "analyst"]) as c:
        r = await c.post("/v1/queue", json={
            "entity_id": str(uuid.uuid4()), "entity_type": "memo", "action_type": "publish_memo",
            "title": "Approve my memo", "assigned_roles": ["analyst"], "requested_by": "me"})
    assert r.status_code == 403
    assert await _items(env) == []


@pytest.mark.asyncio
async def test_requests_for_other_entity_types_are_dead_lettered(env):
    bad = _request(env["tenant"], uuid.uuid4(), action_type="advance_to_diligence")
    assert await env["consumer"].process(bad) == TenantEventConsumer.DEAD_LETTERED
    assert await _items(env) == []
