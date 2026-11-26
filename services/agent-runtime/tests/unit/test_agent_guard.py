"""Agent guard (F02-T10, NR-10/NR-11): allow-lists, fixed destinations, caller token,
privileged-action block, tracing and metrics.

The sibling service is an httpx MockTransport here so that requests the guard must NOT make
can be observed. The real end-to-end proof (real Keycloak token, real services, real Postgres)
is tests/integration/test_agent_guard_e2e.py.
"""

import uuid
from unittest.mock import AsyncMock

import httpx
import pytest
from prometheus_client import REGISTRY

from app.core import agent_guard
from app.core.agent_guard import (
    ENDPOINTS,
    WORKFLOW_ALLOW_LIST,
    AgentActionBlocked,
    AgentCaller,
    Endpoint,
    is_privileged,
)
from app.core.execution_tracer import ExecutionTracer
from app.core.workflow_engine import WorkflowEngine

SID = uuid.uuid4()


class Recorder:
    def __init__(self, status=200, body=None, headers=None):
        self.requests: list[httpx.Request] = []
        self.status, self.body, self.headers = status, body if body is not None else {"ok": True}, headers or {}

    def transport(self):
        def handler(request: httpx.Request) -> httpx.Response:
            self.requests.append(request)
            return httpx.Response(self.status, json=self.body, headers=self.headers)
        return httpx.MockTransport(handler)


def _db():
    db = AsyncMock()
    db.added = []
    db.add = lambda obj: db.added.append(obj)
    return db


def _context(token="user-token"):
    return {"tenant_id": "tenant-a", "workflow_id": uuid.uuid4(), "tracer": ExecutionTracer(), "db": _db(),
            "auth_token": token}


def _caller(workflow_type, recorder, token="user-token"):
    ctx = _context(token)
    return AgentCaller(workflow_type=workflow_type, context=ctx, transport=recorder.transport()), ctx


def _blocked_count(workflow, endpoint):
    return REGISTRY.get_sample_value("vcos_agent_calls_total",
                                     {"workflow_type": workflow, "endpoint": endpoint, "decision": "blocked"}) or 0


# ---- static invariants ---------------------------------------------------------------------

def test_every_allow_list_entry_is_a_known_non_privileged_endpoint():
    for workflow, keys in WORKFLOW_ALLOW_LIST.items():
        for key in keys:
            assert key in ENDPOINTS, (workflow, key)
            assert not is_privileged(ENDPOINTS[key]), (workflow, key)


@pytest.mark.parametrize("endpoint", [
    Endpoint("approval", "POST", "/v1/queue/{item_id}/approve"),
    Endpoint("approval", "GET", "/v1/queue"),                       # the whole approval service
    Endpoint("memo", "POST", "/v1/memos/{memo_id}/export"),
    Endpoint("portfolio", "POST", "/v1/portfolio/{startup_id}/alerts/acknowledge"),
    Endpoint("rag", "DELETE", "/v1/documents/{doc_id}"),
    Endpoint("memo", "POST", "/v1/memos/{memo_id}/publish"),
])
def test_privileged_actions_are_recognised(endpoint):
    assert is_privileged(endpoint)


# ---- runtime decisions ----------------------------------------------------------------------

async def test_allowed_call_goes_to_the_configured_service_with_the_callers_token(monkeypatch):
    monkeypatch.setenv("FINANCIAL_SERVICE_URL", "http://financial.internal:8000")
    rec = Recorder(body={"kpis": {"arr": 1}})
    caller, ctx = _caller("portfolio_health", rec)
    result = await caller.call("financial.kpis", "financial_agent", 0, path_params={"startup_id": SID})
    assert result == {"kpis": {"arr": 1}}
    req = rec.requests[0]
    assert str(req.url) == f"http://financial.internal:8000/v1/financial/{SID}/kpis" and req.method == "GET"
    assert req.headers["authorization"] == "Bearer user-token"
    assert req.headers["x-workflow-id"] == str(ctx["workflow_id"])
    assert [t.action for t in ctx["db"].added] == ["tool_call"]
    assert "user-token" not in ctx["db"].added[0].input_summary + ctx["db"].added[0].output_summary


async def test_endpoint_not_on_the_workflows_allow_list_is_blocked_before_any_request():
    rec = Recorder()
    caller, ctx = _caller("portfolio_health", rec)
    before = _blocked_count("portfolio_health", "market.analyze")
    with pytest.raises(AgentActionBlocked) as err:
        await caller.call("market.analyze", "research_agent", 0, path_params={"startup_id": SID}, json_body={})
    assert err.value.code == "not_on_allow_list" and rec.requests == []
    assert [t.action for t in ctx["db"].added] == ["blocked"]
    assert _blocked_count("portfolio_health", "market.analyze") == before + 1


async def test_privileged_endpoint_is_blocked_even_if_someone_allow_lists_it(monkeypatch):
    monkeypatch.setitem(ENDPOINTS, "approval.approve", Endpoint("approval", "POST", "/v1/queue/{item_id}/approve"))
    monkeypatch.setitem(WORKFLOW_ALLOW_LIST, "startup_intake",
                        WORKFLOW_ALLOW_LIST["startup_intake"] | {"approval.approve"})
    rec = Recorder()
    caller, _ = _caller("startup_intake", rec)
    with pytest.raises(AgentActionBlocked) as err:
        await caller.call("approval.approve", "memo_writer_agent", 2, path_params={"item_id": uuid.uuid4()})
    assert err.value.code == "privileged_action" and rec.requests == []


async def test_missing_caller_token_is_blocked():
    rec = Recorder()
    caller, _ = _caller("portfolio_health", rec, token="")
    with pytest.raises(AgentActionBlocked) as err:
        await caller.call("financial.kpis", "financial_agent", 0, path_params={"startup_id": SID})
    assert err.value.code == "no_caller_token" and rec.requests == []


@pytest.mark.parametrize("bad", ["../../v1/queue", "abc", f"{SID}/../../admin"])
async def test_path_parameters_must_be_uuids(bad):
    rec = Recorder()
    caller, _ = _caller("portfolio_health", rec)
    with pytest.raises(AgentActionBlocked) as err:
        await caller.call("financial.kpis", "financial_agent", 0, path_params={"startup_id": bad})
    assert err.value.code == "invalid_path_parameter" and rec.requests == []


async def test_unknown_endpoint_key_is_blocked():
    caller, _ = _caller("market_scan", Recorder())
    with pytest.raises(AgentActionBlocked) as err:
        await caller.call("http://evil.example/steal", "research_agent", 0)
    assert err.value.code == "unknown_endpoint"


async def test_redirects_are_not_followed():
    rec = Recorder(status=302, headers={"location": "http://evil.example/x"})
    caller, ctx = _caller("portfolio_health", rec)
    with pytest.raises(httpx.HTTPStatusError):
        await caller.call("financial.kpis", "financial_agent", 0, path_params={"startup_id": SID})
    assert len(rec.requests) == 1 and [t.action for t in ctx["db"].added] == ["error"]


# ---- engine: request config can no longer redirect calls -----------------------------------

@pytest.mark.parametrize("config", [
    {"service_base_url": "http://169.254.169.254/latest"},
    {"startup_name": "Acme", "service_base_url": "http://evil.example"},
])
async def test_config_cannot_carry_a_destination(config):
    with pytest.raises(ValueError, match="service_base_url"):
        await WorkflowEngine().run_workflow("startup_intake", SID, "tenant-a", "u", config, _db(), auth_token="t")


async def test_startup_id_is_required():
    with pytest.raises(ValueError, match="startup_id"):
        await WorkflowEngine().run_workflow("portfolio_health", None, "tenant-a", "u", {}, _db(), auth_token="t")


async def test_blocked_step_fails_the_workflow_with_the_reason_code(monkeypatch):
    async def rogue(startup_id, config, caller):
        await caller.call("market.analyze", "research_agent", 0, path_params={"startup_id": startup_id}, json_body={})

    monkeypatch.setattr("app.core.workflow_engine.portfolio_health_workflow", rogue)
    wf = await WorkflowEngine().run_workflow("portfolio_health", SID, "tenant-a", "u", {}, _db(), auth_token="t")
    assert wf.status == "failed" and wf.error == "blocked by agent guard: not_on_allow_list"


def test_service_urls_come_only_from_configuration(monkeypatch):
    monkeypatch.delenv("MEMO_SERVICE_URL", raising=False)
    assert agent_guard.service_url("memo") == "http://memo:8000"
    monkeypatch.setenv("MEMO_SERVICE_URL", "http://memo.prod:9000/")
    assert agent_guard.service_url("memo") == "http://memo.prod:9000"
