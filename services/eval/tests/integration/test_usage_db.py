"""F19-NR-20: per-tenant usage records → weekly cost report → admin-only API.

Real Postgres as ``svc_eval`` under RLS; the shared TenantEventConsumer; the real FastAPI app.
The end-to-end test makes a REAL model call (local Ollama, free) through the real guard and
gateway, publishes its usage record through the real Kafka publisher, reads it back from the
real broker and stores it with the eval consumer.
"""

import json
import os
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import MagicMock

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.consumers.usage_consumer import build_usage_consumer
from app.core.usage_report import iso_week_label, week_start, weekly_usage
from app.main import create_app
from shared.auth.jwt_policy import CurrentUser
from shared.auth.middleware import get_current_user
from shared.db.session import get_tenant_db, make_tenant_sessionmaker, tenant_session
from shared.events.consumer import TenantEventConsumer
from shared.testing_tenancy import DB_URL, provisioned_admin, service_engine

pytestmark = pytest.mark.skipif(not DB_URL, reason="VCOS_TEST_DATABASE_URL not set")
KAFKA = os.environ.get("VCOS_TEST_KAFKA_BOOTSTRAP")
NOW = datetime(2026, 11, 19, 15, 0, tzinfo=timezone.utc)          # Thursday of ISO week 2026-W47


@pytest_asyncio.fixture
async def env():
    admin = await provisioned_admin()
    engine = service_engine("eval")
    a, b = f"vc-{uuid.uuid4().hex[:8]}", f"startup-sandbox:{uuid.uuid4().hex[:8]}"
    publisher = MagicMock()
    consumer = build_usage_consumer(session_factory=make_tenant_sessionmaker(engine), publisher=publisher)
    try:
        yield consumer, engine, admin, a, b, publisher
    finally:
        await engine.dispose()
        async with admin.begin() as conn:
            await conn.execute(text("DELETE FROM usage_records WHERE tenant_id IN (:a, :b)"), {"a": a, "b": b})
        await admin.dispose()


def _event(tenant, *, at, kind="llm", model="anthropic:claude-haiku-5-5", hosting="api", purpose="screening.score",
           cost=0.0015, inp=1000, out=100, cw=0, cr=0, calls=1, escalated=False, event_id=None):
    provider = model.split(":")[0]
    return {"event_id": str(event_id or uuid.uuid4()), "tenant_id": tenant, "occurred_at": at.isoformat(),
            "kind": kind, "purpose": purpose, "task_type": "web_search" if kind == "tool" else "extraction_precise",
            "model": model, "provider": provider, "hosting": hosting, "input_tokens": inp, "output_tokens": out,
            "cache_write_tokens": cw, "cache_read_tokens": cr, "calls": calls, "cost_usd": cost,
            "escalated": escalated, "user_sub": "u1", "workflow_id": None}


async def _count(admin, tenant):
    async with admin.connect() as conn:
        return (await conn.execute(text("SELECT count(*) FROM usage_records WHERE tenant_id = :t"), {"t": tenant})).scalar()


# ------------------------------------------------------------------ consumer
@pytest.mark.asyncio
async def test_a_usage_event_is_stored_once_even_if_redelivered(env):
    consumer, _, admin, a, _, _ = env
    ev = _event(a, at=NOW)
    assert await consumer.process(ev) == TenantEventConsumer.PROCESSED
    assert await consumer.process(ev) == TenantEventConsumer.PROCESSED          # redelivery
    assert await _count(admin, a) == 1


@pytest.mark.asyncio
async def test_invalid_usage_events_are_dead_lettered(env):
    consumer, _, admin, a, _, publisher = env
    no_tenant = _event(a, at=NOW)
    no_tenant.pop("tenant_id")
    assert await consumer.process(no_tenant) == TenantEventConsumer.DEAD_LETTERED
    assert await consumer.process(_event(a, at=NOW, cost=-1.0)) == TenantEventConsumer.DEAD_LETTERED
    assert await consumer.process({**_event(a, at=NOW), "kind": "other"}) == TenantEventConsumer.DEAD_LETTERED
    assert publisher.call_args.args[0] == "vc.llm.usage.deadletter"
    assert await _count(admin, a) == 0


# ------------------------------------------------------------------ weekly report
@pytest.mark.asyncio
async def test_weekly_report_equals_the_sum_of_the_tenants_records(env):
    consumer, engine, _, a, b, _ = env
    last_week = NOW - timedelta(days=7)
    events = [
        _event(a, at=NOW, cost=0.0015, inp=1000, out=100),
        _event(a, at=NOW - timedelta(days=3), model="anthropic:claude-sonnet-5-5", cost=0.012, inp=2000, out=800,
               cr=5000, purpose="memo.section", escalated=True),                     # Monday of W47
        _event(a, at=NOW, model="ollama:llama3.2", hosting="self-hosted", cost=0.0, inp=700, out=50),
        _event(a, at=NOW, kind="tool", model="tavily:search", cost=0.016, inp=0, out=0, calls=2,
               purpose="risk.adverse_events"),
        _event(a, at=last_week, cost=0.25, inp=100000, out=1000),
        _event(b, at=NOW, cost=9.99, inp=1, out=1),                                   # another tenant
    ]
    for ev in events:
        assert await consumer.process(ev) == TenantEventConsumer.PROCESSED

    async with tenant_session(a, make_tenant_sessionmaker(engine)) as db:
        weeks = await weekly_usage(db, a, weeks=3, now=NOW)
    assert [w.week for w in weeks] == ["2026-W45", "2026-W46", "2026-W47"]
    assert [w.in_progress for w in weeks] == [False, False, True]
    w45, w46, w47 = weeks
    assert w45.total_cost_usd == 0 and w45.llm_calls == 0                           # zero weeks are listed
    assert w46.commercial_llm_cost_usd == Decimal("0.25")
    assert w47.commercial_llm_cost_usd == Decimal("0.0015") + Decimal("0.012")      # self-hosted adds 0
    assert w47.tool_cost_usd == Decimal("0.016") and w47.tool_calls == 2
    assert w47.total_cost_usd == Decimal("0.0295")
    assert (w47.llm_calls, w47.escalations) == (3, 1)
    assert w47.by_model["ollama:llama3.2"].input_tokens == 700 and w47.by_model["ollama:llama3.2"].cost_usd == 0
    assert w47.by_model["anthropic:claude-sonnet-5-5"].cache_read_tokens == 5000
    assert set(w47.by_purpose) == {"screening.score", "memo.section", "risk.adverse_events"}
    assert all(Decimal("9.99") != line.cost_usd for line in w47.by_model.values())   # tenant B never counted


@pytest.mark.asyncio
async def test_rls_hides_another_tenants_usage_even_without_the_tenant_filter(env):
    consumer, engine, _, a, b, _ = env
    await consumer.process(_event(a, at=NOW))
    await consumer.process(_event(b, at=NOW))
    async with tenant_session(b, make_tenant_sessionmaker(engine)) as db:
        tenants = (await db.execute(text("SELECT DISTINCT tenant_id FROM usage_records"))).scalars().all()
    assert tenants == [b]


def test_iso_week_boundaries_are_monday_utc():
    assert week_start(datetime(2026, 11, 22, 23, 59, tzinfo=timezone.utc)) == datetime(2026, 11, 16, tzinfo=timezone.utc)
    assert week_start(datetime(2026, 11, 23, 0, 0, tzinfo=timezone.utc)) == datetime(2026, 11, 23, tzinfo=timezone.utc)
    assert iso_week_label(datetime(2026, 12, 28, tzinfo=timezone.utc)) == "2026-W53"
    assert iso_week_label(datetime(2027, 1, 4, tzinfo=timezone.utc)) == "2027-W01"


# ------------------------------------------------------------------ API
def _app(engine, tenant, roles):
    app = create_app()
    factory = make_tenant_sessionmaker(engine)

    async def _user():
        return CurrentUser(sub=f"user-{tenant}", tenant_id=tenant, email="u@example.com", roles=roles, name="u")

    async def _db():
        async with tenant_session(tenant, factory) as session:
            yield session

    app.dependency_overrides[get_current_user] = _user
    app.dependency_overrides[get_tenant_db] = _db
    return app


async def _get(app, path):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        return await c.get(path)


@pytest.mark.asyncio
async def test_tenant_admin_gets_the_weekly_report_for_their_tenant_only(env):
    consumer, engine, _, a, b, _ = env
    await consumer.process(_event(a, at=datetime.now(timezone.utc), cost=0.5))
    await consumer.process(_event(b, at=datetime.now(timezone.utc), cost=7.0))
    resp = await _get(_app(engine, b, ["admin"]), "/v1/usage/weekly?weeks=2")         # a startup admin
    assert resp.status_code == 200
    body = resp.json()
    assert body["tenant_id"] == b and body["currency"] == "USD" and body["price_catalog_version"]
    assert len(body["weeks"]) == 2 and body["weeks"][-1]["in_progress"] is True
    assert body["weeks"][-1]["total_cost_usd"] == 7.0
    assert "0.5" not in json.dumps(body["weeks"][-1]["by_model"])


@pytest.mark.asyncio
@pytest.mark.parametrize("roles", [["analyst"], ["partner"], ["viewer"], []])
async def test_non_admins_get_403(env, roles):
    _, engine, _, a, _, _ = env
    assert (await _get(_app(engine, a, roles), "/v1/usage/weekly")).status_code == 403


@pytest.mark.asyncio
async def test_weeks_parameter_is_bounded(env):
    _, engine, _, a, _, _ = env
    assert (await _get(_app(engine, a, ["admin"]), "/v1/usage/weekly?weeks=0")).status_code == 422
    assert (await _get(_app(engine, a, ["admin"]), "/v1/usage/weekly?weeks=105")).status_code == 422


# ------------------------------------------------------------------ end to end (real model, real Kafka)
@pytest.mark.asyncio
@pytest.mark.skipif(not KAFKA, reason="VCOS_TEST_KAFKA_BOOTSTRAP not set")
async def test_real_model_call_reaches_the_weekly_report_through_kafka(env, monkeypatch):
    from kafka import KafkaConsumer, TopicPartition

    from shared.events import producer as producer_module
    from shared.llm import usage as usage_module
    from shared.llm.gateway import ModelGateway
    from shared.llm.guard import GuardContext, GuardedLLM
    from shared.testing_live import require_ollama

    require_ollama("llama3.2")
    consumer, engine, admin, a, _, _ = env
    monkeypatch.setenv("KAFKA_BOOTSTRAP_SERVERS", KAFKA)
    monkeypatch.setattr(producer_module, "kafka_producer", producer_module.KafkaProducer())
    topic = "vc.llm.usage"
    reader = KafkaConsumer(bootstrap_servers=KAFKA, enable_auto_commit=False,
                           value_deserializer=lambda v: json.loads(v.decode("utf-8")))
    tp = TopicPartition(topic, 0)
    try:
        start = reader.end_offsets([tp]).get(tp, 0) if topic in reader.topics() else 0

        publisher = usage_module._KafkaUsagePublisher()                             # the production sink
        usage_module.set_usage_sink(publisher)
        guard = GuardedLLM(ModelGateway()).bind(GuardContext(tenant_id=a, purpose="test.usage.e2e",
                                                             user_sub="u1", roles=("analyst",)))
        result = guard.complete("summarize_short", "Summarise in five words.",
                                untrusted=[guard.untrusted("Acme Robotics builds warehouse robots.")], max_tokens=40)
        assert result.text.strip()
        assert publisher.flush(30), "usage record was not handed to Kafka"

        reader.assign([tp])
        reader.seek(tp, start)
        mine = []
        for _ in range(20):
            for records in reader.poll(timeout_ms=1000).values():
                mine += [r.value for r in records if r.value.get("tenant_id") == a]
            if mine:
                break
        assert len(mine) == 1, "exactly one usage record for one model call"
        assert await consumer.process(mine[0]) == TenantEventConsumer.PROCESSED
    finally:
        usage_module.set_usage_sink(None)
        reader.close()

    async with tenant_session(a, make_tenant_sessionmaker(engine)) as db:
        (week,) = [w for w in await weekly_usage(db, a, weeks=1)]
    line = week.by_model["ollama:llama3.2"]
    assert line.calls == 1 and line.input_tokens > 0 and line.output_tokens > 0 and line.cost_usd == 0
    assert week.by_purpose["test.usage.e2e"].calls == 1
    async with admin.connect() as conn:
        stored = (await conn.execute(text("SELECT * FROM usage_records WHERE tenant_id = :t"), {"t": a})).mappings().one()
    assert "Acme" not in json.dumps({k: str(v) for k, v in stored.items()})        # content-free
