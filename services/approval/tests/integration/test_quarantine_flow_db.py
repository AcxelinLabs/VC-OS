"""F02-T05 / NR-07, approval side, on real stores: Postgres as ``svc_approval`` (RLS) and a real
Kafka broker.

* a quarantine notice becomes ONE pending, admin-only review item with reason labels only;
* only an admin can decide it; users cannot create such items themselves;
* the decision is published on ``vc.approval.decided`` (ingestion acts on it — its own e2e test);
* if publishing fails, the decision is NOT saved (retry possible).

Needs VCOS_LIVE_TESTS=1, VCOS_TEST_DATABASE_URL, VCOS_TEST_KAFKA_BOOTSTRAP.
"""

import json
import os
import uuid

import pytest
from fastapi import Request
import httpx
from kafka import KafkaAdminClient, KafkaConsumer, TopicPartition
from kafka.admin import NewTopic
from sqlalchemy import text

import app.api.queue as queue_api
from app.consumers.quarantine_consumer import build_quarantine_consumer
from app.main import create_app
from shared.auth.middleware import get_current_user
from shared.db.session import make_tenant_sessionmaker
from shared.events.consumer import TenantEventConsumer
from shared.events.producer import KafkaProducer
from shared.events.topics import KafkaTopic
from shared.testing_live import require_live
from shared.testing_tenancy import bind_app, provisioned_admin, service_engine, user_for

DECIDED = str(KafkaTopic.APPROVAL_DECIDED)


def _ensure_topic():
    admin = KafkaAdminClient(bootstrap_servers=os.environ["VCOS_TEST_KAFKA_BOOTSTRAP"])
    try:
        if DECIDED not in set(admin.list_topics()):
            admin.create_topics([NewTopic(DECIDED, num_partitions=1, replication_factor=1)])
    finally:
        admin.close()


def _end(topic):
    c = KafkaConsumer(bootstrap_servers=os.environ["VCOS_TEST_KAFKA_BOOTSTRAP"])
    try:
        tp = TopicPartition(topic, 0)
        c.partitions_for_topic(topic)
        return c.end_offsets([tp])[tp]
    finally:
        c.close()


def _since(topic, start):
    c = KafkaConsumer(bootstrap_servers=os.environ["VCOS_TEST_KAFKA_BOOTSTRAP"], consumer_timeout_ms=5000,
                      value_deserializer=lambda b: json.loads(b))
    try:
        tp = TopicPartition(topic, 0)
        c.assign([tp])
        c.seek(tp, start)
        return [m.value for m in c]
    finally:
        c.close()


@pytest.fixture
async def env(monkeypatch):
    require_live("VCOS_TEST_DATABASE_URL", "VCOS_TEST_KAFKA_BOOTSTRAP")
    monkeypatch.setenv("KAFKA_BOOTSTRAP_SERVERS", os.environ["VCOS_TEST_KAFKA_BOOTSTRAP"])
    _ensure_topic()
    producer = KafkaProducer()
    monkeypatch.setattr(queue_api, "_publisher", lambda: producer.publish)
    admin = await provisioned_admin()
    engine = service_engine("approval")
    tenant = f"qa-{uuid.uuid4().hex[:8]}"
    consumer = build_quarantine_consumer(session_factory=make_tenant_sessionmaker(engine), publisher=producer.publish,
                                         retry_backoff_seconds=0)
    try:
        yield {"tenant": tenant, "admin": admin, "engine": engine, "consumer": consumer}
    finally:
        producer.close()
        await engine.dispose()
        async with admin.begin() as conn:
            await conn.execute(text("DELETE FROM decisions WHERE tenant_id = :t"), {"t": tenant})
            await conn.execute(text("DELETE FROM review_items WHERE tenant_id = :t"), {"t": tenant})
        await admin.dispose()


def _notice(tenant, doc_id):
    return {"tenant_id": tenant, "document_id": str(doc_id), "codes": {"ssn": 2, "phi": 1},
            "file_type": "pdf", "source_type": "file_upload"}


async def _items(env):
    async with env["admin"].connect() as conn:
        return (await conn.execute(text(
            "SELECT id, entity_id, entity_type, action_type, status, priority, assigned_roles::text AS roles, "
            "description FROM review_items WHERE tenant_id = :t"), {"t": env["tenant"]})).all()


def _client(env, roles):
    app = create_app()
    bind_app(app, env["engine"])

    async def _user(request: Request):
        return user_for(env["tenant"], roles)

    app.dependency_overrides[get_current_user] = _user
    # same event loop as the DB pool (TestClient would run the app in another loop)
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://approval")


async def test_quarantine_notice_creates_one_admin_only_item_without_content(env):
    doc_id = uuid.uuid4()
    assert await env["consumer"].process(_notice(env["tenant"], doc_id)) == TenantEventConsumer.PROCESSED
    assert await env["consumer"].process(_notice(env["tenant"], doc_id)) == TenantEventConsumer.PROCESSED  # redelivery
    items = await _items(env)
    assert len(items) == 1
    item = items[0]
    assert (item.entity_id, item.entity_type, item.action_type, item.status, item.priority) == (
        doc_id, "raw_document", "document_quarantine", "pending", 1)
    assert json.loads(item.roles) == ["admin"]
    assert "US SSN ×2" in item.description and "health information (PHI) ×1" in item.description


async def test_only_an_admin_can_decide_and_the_decision_is_published(env):
    doc_id = uuid.uuid4()
    await env["consumer"].process(_notice(env["tenant"], doc_id))
    item_id = (await _items(env))[0].id
    start = _end(DECIDED)

    async with _client(env, ["analyst", "partner"]) as client:
        denied = await client.post(f"/v1/queue/{item_id}/approve", json={"comment": "ok"})
    assert denied.status_code == 403
    assert [m for m in _since(DECIDED, start) if m["entity_id"] == str(doc_id)] == []

    async with _client(env, ["admin"]) as client:
        ok = await client.post(f"/v1/queue/{item_id}/approve", json={"comment": "false positive"})
    assert ok.status_code == 200, ok.text
    events = [m for m in _since(DECIDED, start) if m["entity_id"] == str(doc_id)]
    assert len(events) == 1
    e = events[0]
    assert (e["tenant_id"], e["action_type"], e["entity_type"], e["decision"]) == (
        env["tenant"], "document_quarantine", "raw_document", "approved")
    assert (await _items(env))[0].status == "approved"


async def test_failed_publish_saves_no_decision(env, monkeypatch):
    """Scripted failure path (a broker outage cannot be produced on demand reliably)."""
    doc_id = uuid.uuid4()
    await env["consumer"].process(_notice(env["tenant"], doc_id))
    item_id = (await _items(env))[0].id

    def down(*args):
        raise ConnectionError("broker unavailable")

    monkeypatch.setattr(queue_api, "_publisher", lambda: down)
    async with _client(env, ["admin"]) as client:
        resp = await client.post(f"/v1/queue/{item_id}/reject", json={"comment": "keep"})
    assert resp.status_code == 503
    assert (await _items(env))[0].status == "pending"
    async with env["admin"].connect() as conn:
        assert (await conn.execute(text("SELECT count(*) FROM decisions WHERE review_item_id = :i"),
                                   {"i": item_id})).scalar() == 0


@pytest.mark.parametrize("action_type", ["document_quarantine", "guard_review"])
async def test_users_cannot_create_system_review_items(env, action_type):
    async with _client(env, ["admin"]) as client:
        resp = await client.post("/v1/queue", json={
            "entity_id": str(uuid.uuid4()), "entity_type": "raw_document", "action_type": action_type,
            "title": "release my doc", "assigned_roles": ["admin"], "requested_by": "someone"})
    # refused by the request schema (422); the route also refuses these types (403) as a second check
    assert resp.status_code in (403, 422)
    assert await _items(env) == []


async def test_hidden_text_review_request_creates_one_content_free_item(env):
    """F02-T06: ingestion's hidden-text review request (as published on vc.guard.review_requested)
    becomes ONE pending item titled for the reviewer, with reason codes only."""
    from app.consumers.guard_review_consumer import build_guard_review_consumer

    consumer = build_guard_review_consumer(session_factory=make_tenant_sessionmaker(env["engine"]),
                                           retry_backoff_seconds=0)
    doc_id = uuid.uuid4()
    event = {"tenant_id": env["tenant"], "entity_type": "raw_document", "entity_id": str(doc_id),
             "purpose": "ingestion.hidden_text", "requested_by": "vcos-ingestion",
             "codes": ["hidden_text:no_contrast", "hidden_injection:override_instructions"]}
    assert await consumer.process(event) == TenantEventConsumer.PROCESSED
    assert await consumer.process(event) == TenantEventConsumer.PROCESSED      # redelivery: no duplicate
    async with env["admin"].connect() as conn:
        rows = (await conn.execute(text(
            "SELECT title, description, action_type, status, assigned_roles::text AS roles FROM review_items "
            "WHERE tenant_id = :t AND entity_id = :e"), {"t": env["tenant"], "e": doc_id})).all()
    assert len(rows) == 1
    row = rows[0]
    assert (row.title, row.action_type, row.status) == ("Hidden text found in an uploaded document", "guard_review",
                                                        "pending")
    assert row.description == "Reason codes: hidden_text:no_contrast, hidden_injection:override_instructions"
    assert json.loads(row.roles) == ["partner", "admin"]
