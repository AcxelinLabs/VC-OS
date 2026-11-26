"""F07 on real Postgres as svc_memo under RLS: TC-GAP-D2-01…05, NR-06/08/10/11 and the export route.

API through the real FastAPI app (``get_tenant_db`` path, tenant from a test header); decisions
through the real ``TenantEventConsumer`` on ``vc.approval.decided`` payloads exactly as the approval
service publishes them. Kafka publishing is captured (the cross-service round trip through a real
broker is the UI e2e test, frontend/e2e/memo-approval.spec.ts).
"""

import io
import json
import uuid

import httpx
import pytest
from fastapi import Request
import pytest_asyncio
from pypdf import PdfReader
from sqlalchemy import text

from app.consumers.approval_decided_consumer import build_approval_decided_consumer
from shared.auth.middleware import CurrentUser, get_current_user
from shared.db.session import make_tenant_sessionmaker
from shared.events.consumer import TenantEventConsumer
from shared.testing_tenancy import DB_URL, bind_app, provisioned_admin, service_engine

pytestmark = pytest.mark.skipif(not DB_URL, reason="VCOS_TEST_DATABASE_URL not set")

SECTIONS = {"executive_summary": {
    "content": "Helios Grid has $1M ARR [1].",
    "citations": [{"claim": "Helios Grid has $1M ARR", "source_document": "deck.pdf", "source_chunk_id": "c1",
                   "page_number": 3, "confidence": 0.9, "source_document_id": "d1", "source_deleted": False}],
    "unsupported": []}}


@pytest.fixture(autouse=True)
def published(monkeypatch):
    sent = []
    monkeypatch.setattr("shared.events.producer.kafka_producer.publish", lambda *a, **k: sent.append(a))
    return sent


@pytest_asyncio.fixture
async def world():
    admin = await provisioned_admin()
    engine = service_engine("memo")
    tenant, other = f"vc-{uuid.uuid4().hex[:8]}", f"vc-{uuid.uuid4().hex[:8]}"
    from app.main import create_app

    app = create_app()
    bind_app(app, engine)

    async def _user(request: Request) -> CurrentUser:          # roles from a test header (stands in for the JWT)
        roles = request.headers.get("x-test-roles", "analyst").split(",")
        return CurrentUser(sub=request.headers.get("x-test-sub", "analyst-1"), tenant_id=request.headers["x-test-tenant"],
                           email="u@example.com", roles=roles, name="u")

    app.dependency_overrides[get_current_user] = _user
    notes = []
    consumer = build_approval_decided_consumer(session_factory=make_tenant_sessionmaker(engine),
                                               publisher=lambda *a, **k: None,
                                               notify=lambda topic, event, key=None: notes.append((str(topic), event)))
    memo_id = uuid.uuid4()
    async with admin.begin() as conn:
        await conn.execute(text(
            "INSERT INTO memos (id, tenant_id, startup_id, title, status, sections_json, generated_by, current_version, "
            "recommendation, composite_score) VALUES (:id, :t, :s, 'Investment memo: Helios Grid', 'draft', "
            "CAST(:j AS json), 'analyst-1', 1, 'watch', 72.5)"),
            {"id": memo_id, "t": tenant, "s": uuid.uuid4(), "j": json.dumps(SECTIONS)})
        await conn.execute(text(
            "INSERT INTO memo_versions (id, tenant_id, memo_id, version_number, sections_json, changed_by, change_summary) "
            "VALUES (:id, :t, :m, 1, CAST(:j AS json), 'analyst-1', 'generated')"),
            {"id": uuid.uuid4(), "t": tenant, "m": memo_id, "j": json.dumps(SECTIONS)})
    client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t")
    try:
        yield dict(client=client, admin=admin, tenant=tenant, other=other, memo=str(memo_id), consumer=consumer,
                   notes=notes)
    finally:
        await client.aclose()
        await engine.dispose()
        async with admin.begin() as conn:
            for table in ("memo_versions", "memos"):
                await conn.execute(text(f"DELETE FROM {table} WHERE tenant_id IN (:a, :b)"), {"a": tenant, "b": other})
        await admin.dispose()


def _h(w, roles="analyst", sub="analyst-1", tenant=None):
    return {"x-test-tenant": tenant or w["tenant"], "x-test-roles": roles, "x-test-sub": sub}


def _decision(w, decision, version, comment=None, item=None):
    return {"tenant_id": w["tenant"], "review_item_id": str(item or uuid.uuid4()), "entity_type": "memo",
            "entity_id": w["memo"], "action_type": "publish_memo", "decision": decision, "decided_by": "partner-7",
            "entity_version": version, "comment": comment}


async def _get(w, **h):
    r = await w["client"].get(f"/v1/memos/{w['memo']}", headers=_h(w, **h))
    assert r.status_code == 200, r.text
    return r.json()


async def _submit(w, published):
    r = await w["client"].post(f"/v1/memos/{w['memo']}/submit", headers=_h(w))
    assert r.status_code == 200, r.text
    return r.json()


@pytest.mark.asyncio
async def test_tc_gap_d2_01_submit_publishes_an_approval_request_and_locks_edits(world, published):
    w = world
    memo = await _submit(w, published)
    assert (memo["status"], memo["submitted_version"], memo["submitted_by"]) == ("pending_approval", 1, "analyst-1")
    topic, event, key = published[-1]
    assert str(topic) == "vc.approval.requested" and key == w["memo"]
    assert (event.entity_type, event.action_type, event.entity_version, event.tenant_id) == (
        "memo", "publish_memo", 1, w["tenant"])
    assert "Helios Grid has" not in event.model_dump_json()                     # no memo text in the event
    r = await w["client"].put(f"/v1/memos/{w['memo']}", headers=_h(w), json={"section_name": "team", "content": "x"})
    assert r.status_code == 409                                                  # pending → not editable
    r = await w["client"].post(f"/v1/memos/{w['memo']}/submit", headers=_h(w))
    assert r.status_code == 409                                                  # already pending


@pytest.mark.asyncio
async def test_tc_gap_d2_02_and_05_approval_is_recorded_and_the_approved_memo_is_immutable(world, published):
    w = world
    await _submit(w, published)
    item = uuid.uuid4()
    assert await w["consumer"].process(_decision(w, "approved", 1, item=item)) == TenantEventConsumer.PROCESSED
    memo = await _get(w)
    assert (memo["status"], memo["approved_version"], memo["approved_by"]) == ("approved", 1, "partner-7")
    assert memo["approved_at"] and memo["last_decision"] == "approved"
    # F07-NR-11: the submitter is told (fixed kind, by user id, link built from the memo id)
    (topic, note), = w["notes"]
    assert (topic, note.kind, note.recipient_sub, note.entity_id) == (
        "vc.notification.requested", "memo_approved", "analyst-1", w["memo"])
    # redelivery changes nothing and sends nothing new
    assert await w["consumer"].process(_decision(w, "approved", 1, item=item)) == TenantEventConsumer.PROCESSED
    assert len(w["notes"]) == 1
    # TC-GAP-D2-05: edit of an approved memo → 409
    r = await w["client"].put(f"/v1/memos/{w['memo']}", headers=_h(w), json={"section_name": "team", "content": "x"})
    assert r.status_code == 409
    # NR-06: explicit new draft → version 2 draft; the approved version stays exportable
    r = await w["client"].post(f"/v1/memos/{w['memo']}/new-draft", headers=_h(w))
    assert r.status_code == 200 and (r.json()["status"], r.json()["current_version"], r.json()["approved_version"]) == (
        "draft", 2, 1)
    r = await w["client"].put(f"/v1/memos/{w['memo']}", headers=_h(w),
                              json={"section_name": "executive_summary", "content": "Changed after approval [1]."})
    assert r.status_code == 200 and r.json()["current_version"] == 3
    old = await w["client"].get(f"/v1/memos/{w['memo']}/export?format=md&version=1", headers=_h(w, roles="viewer"))
    assert old.status_code == 200 and "Approved — version 1, approved by user partner-7" in old.text
    assert "Helios Grid has $1M ARR [1]." in old.text and "Changed after approval" not in old.text
    new = await w["client"].get(f"/v1/memos/{w['memo']}/export?format=md", headers=_h(w, roles="viewer"))
    assert "DRAFT — version 3, not approved." in new.text and "Changed after approval" in new.text


@pytest.mark.asyncio
async def test_tc_gap_d2_04_rejection_returns_to_draft_with_the_reason(world, published):
    w = world
    await _submit(w, published)
    assert await w["consumer"].process(_decision(w, "rejected", 1, comment="Add the cap table.")) == \
        TenantEventConsumer.PROCESSED
    memo = await _get(w)
    assert (memo["status"], memo["last_decision"], memo["last_decision_reason"]) == ("draft", "rejected",
                                                                                   "Add the cap table.")
    assert memo["approved_version"] is None
    assert w["notes"][-1][1].kind == "memo_returned"
    r = await w["client"].put(f"/v1/memos/{w['memo']}", headers=_h(w), json={"section_name": "team", "content": "x"})
    assert r.status_code == 200                                                  # editable again


@pytest.mark.asyncio
async def test_nr_10_stale_or_foreign_decisions_change_nothing(world, published):
    w = world
    # a decision for a memo that was never submitted
    assert await w["consumer"].process(_decision(w, "approved", 1)) == TenantEventConsumer.PROCESSED
    assert (await _get(w))["status"] == "draft"
    await _submit(w, published)
    # wrong version, another tenant's event for this memo id, other action types
    await w["consumer"].process(_decision(w, "approved", 7))
    foreign = {**_decision(w, "approved", 1), "tenant_id": w["other"]}
    await w["consumer"].process(foreign)
    await w["consumer"].process({**_decision(w, "approved", 1), "action_type": "guard_review"})
    memo = await _get(w)
    assert memo["status"] == "pending_approval" and memo["approved_version"] is None
    assert w["notes"] == []


@pytest.mark.asyncio
async def test_submit_fails_closed_when_the_request_cannot_be_published(world, monkeypatch):
    w = world

    def broken(*a, **k):
        raise ConnectionError("broker down")

    monkeypatch.setattr("shared.events.producer.kafka_producer.publish", broken)
    r = await w["client"].post(f"/v1/memos/{w['memo']}/submit", headers=_h(w))
    assert r.status_code == 503
    assert (await _get(w))["status"] == "draft"                                  # nothing was saved


@pytest.mark.asyncio
async def test_roles_viewer_cannot_submit_but_can_export(world, published):
    w = world
    r = await w["client"].post(f"/v1/memos/{w['memo']}/submit", headers=_h(w, roles="viewer"))
    assert r.status_code == 403
    r = await w["client"].get(f"/v1/memos/{w['memo']}/export?format=pdf", headers=_h(w, roles="viewer"))
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert r.headers["content-disposition"].startswith('attachment; filename="Investment-memo--Helios-Grid-v1.pdf"')
    assert r.headers["x-content-type-options"] == "nosniff"
    text_ = "\n".join(p.extract_text() for p in PdfReader(io.BytesIO(r.content)).pages)
    assert "DRAFT — version 1, not approved." in text_ and "deck.pdf, p. 3" in text_
    assert f"Confidential — workspace {w['tenant']}." in text_


@pytest.mark.asyncio
async def test_nr_08_another_tenant_cannot_read_or_export_the_memo(world):
    w = world
    for path in ("", "/export?format=md", "/export?format=pdf", "/versions"):
        r = await w["client"].get(f"/v1/memos/{w['memo']}{path}", headers=_h(w, tenant=w["other"], roles="admin"))
        assert r.status_code == 404, path
    r = await w["client"].post(f"/v1/memos/{w['memo']}/submit", headers=_h(w, tenant=w["other"]))
    assert r.status_code == 404
    r = await w["client"].get("/v1/memos/not-a-uuid/export?format=md", headers=_h(w))
    assert r.status_code == 404
    r = await w["client"].get(f"/v1/memos/{w['memo']}/export?format=docx", headers=_h(w))
    assert r.status_code == 422                                                  # DOCX is not offered
