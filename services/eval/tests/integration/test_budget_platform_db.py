"""F29-NR-11/12: budget alerts and the platform cost report — real Postgres as svc_eval under RLS,
through the real usage and settings consumers."""

import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import text

from app.consumers.usage_consumer import build_settings_consumer, build_usage_consumer
from app.main import create_app
from shared.auth.jwt_policy import CurrentUser
from shared.auth.middleware import get_current_user
from shared.db.session import get_tenant_db, make_tenant_sessionmaker, tenant_session
from shared.events.consumer import TenantEventConsumer
from shared.testing_tenancy import DB_URL, provisioned_admin, service_engine

pytestmark = pytest.mark.skipif(not DB_URL, reason="VCOS_TEST_DATABASE_URL not set")
PLATFORM = "vcos-platform"


@pytest_asyncio.fixture
async def env(monkeypatch):
    monkeypatch.setenv("PLATFORM_TENANT_ID", PLATFORM)
    admin = await provisioned_admin()
    engine = service_engine("eval")
    a, b = f"vc-{uuid.uuid4().hex[:8]}", f"vc-{uuid.uuid4().hex[:8]}"
    notes = []
    factory = make_tenant_sessionmaker(engine)
    usage = build_usage_consumer(session_factory=factory, publisher=MagicMock(),
                                 notify=lambda topic, event, key=None: notes.append((str(topic), event)))
    settings = build_settings_consumer(session_factory=factory, publisher=MagicMock())
    try:
        yield dict(engine=engine, admin=admin, a=a, b=b, usage=usage, settings=settings, notes=notes, factory=factory)
    finally:
        await engine.dispose()
        async with admin.begin() as conn:
            for table in ("usage_records", "tenant_budgets", "budget_alerts"):
                await conn.execute(text(f'DELETE FROM "{table}" WHERE tenant_id IN (:a, :b)'), {"a": a, "b": b})
            await conn.execute(text("DELETE FROM platform_usage_records WHERE subject_tenant_id IN (:a, :b)"),
                               {"a": a, "b": b})
        await admin.dispose()


def _usage(tenant, cost, at=None, **over):
    return {"event_id": str(uuid.uuid4()), "tenant_id": tenant, "occurred_at": (at or datetime.now(timezone.utc)).isoformat(),
            "kind": "llm", "purpose": "memo.section", "task_type": "analysis", "model": "anthropic:claude-sonnet-5-5",
            "provider": "anthropic", "hosting": "api", "input_tokens": 1000, "output_tokens": 100, "cost_usd": cost, **over}


def _settings(tenant, version, budget):
    return {"tenant_id": tenant, "version": version, "ai_policy": "default", "monthly_budget_usd": budget,
            "web_research_enabled": True, "changed_by": "admin-1"}


@pytest.mark.asyncio
async def test_budget_alerts_fire_once_per_threshold_per_month(env):
    a = env["a"]
    assert await env["settings"].process(_settings(a, 1, 10.0)) == TenantEventConsumer.PROCESSED
    for cost in (5.0, 2.9):                                            # 79 %: nothing
        assert await env["usage"].process(_usage(a, cost)) == TenantEventConsumer.PROCESSED
    assert env["notes"] == []
    assert await env["usage"].process(_usage(a, 0.2)) == TenantEventConsumer.PROCESSED       # 81 %
    assert await env["usage"].process(_usage(a, 0.5)) == TenantEventConsumer.PROCESSED       # 86 %: no repeat
    redelivered = _usage(a, 5.0)
    assert await env["usage"].process(redelivered) == TenantEventConsumer.PROCESSED          # 136 %
    assert await env["usage"].process(redelivered) == TenantEventConsumer.PROCESSED          # redelivery
    sent = [(e.kind, e.recipient_role, e.params["threshold"]) for _, e in env["notes"]]
    assert sent == [("budget_threshold", "admin", 80), ("budget_threshold", "admin", 100)]
    assert env["notes"][0][1].params == {"threshold": 80, "cost": "$8.10", "budget": "$10.00"}
    async with env["admin"].connect() as conn:
        rows = (await conn.execute(text("SELECT threshold FROM budget_alerts WHERE tenant_id = :t ORDER BY threshold"),
                                   {"t": a})).scalars().all()
    assert rows == [80, 100]


@pytest.mark.asyncio
async def test_no_budget_means_no_alerts_and_older_settings_never_win(env):
    a = env["a"]
    await env["usage"].process(_usage(a, 50.0))
    assert env["notes"] == []
    await env["settings"].process(_settings(a, 3, 100.0))
    await env["settings"].process(_settings(a, 2, 1.0))                 # out-of-order older event
    async with env["admin"].connect() as conn:
        assert (await conn.execute(text("SELECT monthly_budget_usd FROM tenant_budgets WHERE tenant_id = :t"),
                                   {"t": a})).scalar() == 100


@pytest.mark.asyncio
async def test_last_months_cost_does_not_count(env):
    a = env["a"]
    await env["settings"].process(_settings(a, 1, 10.0))
    now = datetime.now(timezone.utc)
    last_month = now.replace(day=1) - timedelta(days=1)
    await env["usage"].process(_usage(a, 9.0, at=last_month))
    await env["usage"].process(_usage(a, 1.0, at=now))
    assert env["notes"] == []


def _platform_app(env, tenant, roles):
    app = create_app()

    async def _user():
        return CurrentUser(sub="u", tenant_id=tenant, email="u@x", roles=roles, name="u")

    async def _db():
        async with tenant_session(tenant, env["factory"]) as session:
            yield session

    app.dependency_overrides[get_current_user] = _user
    app.dependency_overrides[get_tenant_db] = _db
    return app


async def _get(app, path):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        return await c.get(path)


@pytest.mark.asyncio
async def test_platform_report_totals_each_tenant_from_the_mirror_only(env):
    a, b = env["a"], env["b"]
    for ev in (_usage(a, 1.5), _usage(a, 0.016, kind="tool", model="tavily:search", provider="tavily", input_tokens=0,
                                      output_tokens=0, calls=2),
               _usage(a, 0.0, model="ollama:llama3.2", provider="ollama", hosting="self-hosted"), _usage(b, 3.0)):
        assert await env["usage"].process(ev) == TenantEventConsumer.PROCESSED
    r = await _get(_platform_app(env, PLATFORM, ["platform_viewer"]), "/v1/platform/usage/weekly?weeks=2")
    assert r.status_code == 200, r.text
    tenants = {t["tenant_id"]: t for t in r.json()["tenants"]}
    week = tenants[a]["weeks"][-1]
    assert (week["commercial_llm_cost_usd"], week["tool_cost_usd"], week["total_cost_usd"]) == (1.5, 0.016, 1.516)
    assert (week["llm_calls"], week["tool_calls"]) == (2, 2)
    assert tenants[b]["total_cost_usd"] == 3.0
    csv_resp = await _get(_platform_app(env, PLATFORM, ["platform_admin"]), "/v1/platform/usage/weekly.csv?weeks=1")
    assert csv_resp.status_code == 200 and csv_resp.headers["content-type"].startswith("text/csv")
    assert f"{a},{week['week']},1.500000,0.016000,1.516000,2,2" in csv_resp.text

    # a tenant's own session never sees the mirror; non-platform users get 403
    async with tenant_session(a, env["factory"]) as db:
        assert (await db.execute(text("SELECT count(*) FROM platform_usage_records"))).scalar() == 0
    for tenant, roles in ((a, ["admin"]), (a, ["platform_admin"]), (PLATFORM, ["admin"])):
        assert (await _get(_platform_app(env, tenant, roles), "/v1/platform/usage/weekly")).status_code == 403
