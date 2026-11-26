"""F02-T10 end to end, all real: Keycloak (project realm) issues the user's token, the
agent-runtime engine runs on Postgres as ``svc_agent_runtime`` with RLS, and the financial and
portfolio services (uvicorn, own DB roles) verify the FORWARDED token against Keycloak.

Start the stack with tools/ci/agent_e2e_stack.ps1 up, then run with VCOS_LIVE_TESTS=1,
VCOS_TEST_KEYCLOAK=1, VCOS_TEST_AGENT_SERVICES=1. Missing pieces fail the test (R-EV-07).

The realm's demo user and client secret are read from infrastructure/keycloak/realm-export.json
(seed values for local development); they are never printed.
"""

import json
import os
import uuid
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select, text

from app.core.workflow_engine import WorkflowEngine
from app.models.execution_trace import ExecutionTrace
from shared.db.session import make_tenant_sessionmaker, tenant_session
from shared.testing_live import require_live
from shared.testing_tenancy import provisioned_admin, service_engine

REALM = Path(__file__).resolve().parents[4] / "infrastructure" / "keycloak" / "realm-export.json"
TENANT = "fund-demo"          # tenant_id attribute of the realm's demo users


def _password_token() -> str:
    realm = json.loads(REALM.read_text(encoding="utf-8"))
    client = next(c for c in realm["clients"] if c["clientId"] == "vc-os-api")
    user = next(u for u in realm["users"] if u["username"] == "analyst@vcfund.com")
    resp = httpx.post(f"{os.environ['VCOS_TEST_KEYCLOAK']}/realms/vc-os/protocol/openid-connect/token", data={
        "grant_type": "password", "client_id": "vc-os-api", "client_secret": client["secret"],
        "username": user["username"], "password": user["credentials"][0]["value"], "scope": "openid"}, timeout=30)
    resp.raise_for_status()
    return resp.json()["access_token"]


@pytest.fixture
async def stack(monkeypatch):
    require_live("VCOS_TEST_DATABASE_URL", "VCOS_TEST_KEYCLOAK", "VCOS_TEST_FINANCIAL_URL", "VCOS_TEST_PORTFOLIO_URL")
    monkeypatch.setenv("FINANCIAL_SERVICE_URL", os.environ["VCOS_TEST_FINANCIAL_URL"])
    monkeypatch.setenv("PORTFOLIO_SERVICE_URL", os.environ["VCOS_TEST_PORTFOLIO_URL"])
    admin = await provisioned_admin()
    ours, foreign = uuid.uuid4(), uuid.uuid4()
    async with admin.begin() as conn:     # one snapshot for our tenant, one for another tenant
        for sid, tenant in ((ours, TENANT), (foreign, f"other-{uuid.uuid4().hex[:6]}")):
            await conn.execute(text(
                "INSERT INTO financial_snapshots (id, tenant_id, startup_id, snapshot_date, arr, burn_rate, "
                "cash_on_hand, runway_months, raw_kpis_json, review_required, guard_flags_json) VALUES "
                "(:id, :t, :sid, CURRENT_DATE, 4200000, 250000, 3000000, 12, CAST(:k AS json), false, CAST('[]' AS json))"),
                {"id": uuid.uuid4(), "t": tenant, "sid": sid,
                 "k": json.dumps({"arr": 4200000, "burn_rate": 250000, "cash_on_hand": 3000000})})
    engine = service_engine("agent-runtime")
    try:
        yield {"token": _password_token(), "ours": ours, "foreign": foreign,
               "factory": make_tenant_sessionmaker(engine)}
    finally:
        await engine.dispose()
        async with admin.begin() as conn:
            await conn.execute(text("DELETE FROM financial_snapshots WHERE startup_id IN (:a, :b)"),
                               {"a": ours, "b": foreign})
            await conn.execute(text("DELETE FROM execution_traces WHERE tenant_id = :t AND workflow_id IN "
                                    "(SELECT id FROM workflows WHERE startup_id IN (:a, :b))"),
                               {"t": TENANT, "a": ours, "b": foreign})
            await conn.execute(text("DELETE FROM workflows WHERE startup_id IN (:a, :b)"), {"a": ours, "b": foreign})
        await admin.dispose()


async def _run(stack, startup_id, token):
    async with tenant_session(TENANT, stack["factory"]) as db:
        wf = await WorkflowEngine().run_workflow("portfolio_health", startup_id, TENANT, "analyst", {}, db,
                                                 auth_token=token)
        traces = (await db.execute(select(ExecutionTrace).where(ExecutionTrace.workflow_id == wf.id)
                                   .order_by(ExecutionTrace.step_index))).scalars().all()
        return wf, [(t.action, t.output_summary) for t in traces]


async def test_workflow_runs_with_the_users_forwarded_token(stack):
    wf, steps = await _run(stack, stack["ours"], stack["token"])
    assert wf.status == "completed", wf.error
    result = wf.config_json["_result"]
    assert result["kpis"]["kpis"]["arr"] == 4200000
    assert [a for a, _ in steps] == ["tool_call"] * 4
    assert all(o == "status=200" for _, o in steps)


async def test_service_rejects_a_tampered_forwarded_token(stack):
    head, payload, sig = stack["token"].split(".")
    forged = ".".join([head, payload, sig[:-4] + ("AAAA" if sig[-4:] != "AAAA" else "BBBB")])
    wf, steps = await _run(stack, stack["ours"], forged)
    assert wf.status == "failed" and wf.error == "HTTPStatusError (HTTP 401)"
    assert steps == [("error", "HTTPStatusError status=401")]


async def test_service_applies_the_callers_tenant_to_another_tenants_startup(stack):
    """The agent cannot read another tenant's data: the service scopes by the token's tenant."""
    wf, steps = await _run(stack, stack["foreign"], stack["token"])
    assert wf.status == "failed" and wf.error == "HTTPStatusError (HTTP 404)"
    assert steps[0] == ("error", "HTTPStatusError status=404")
