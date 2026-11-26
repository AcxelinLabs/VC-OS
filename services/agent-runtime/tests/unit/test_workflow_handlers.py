"""Workflow handlers call only real VC-OS endpoints, in order, through the agent guard (F02-T10).

Rewritten 2026-11-19: the old tests asserted calls to endpoints that do not exist
(``/v1/entity/{id}/resolve``, ``/v1/ingestion/ingest`` …). The sibling services are an httpx
MockTransport here to record the exact requests; the end-to-end run against real services is
tests/integration/test_agent_guard_e2e.py.
"""

import json
import uuid
from unittest.mock import AsyncMock

import httpx
import pytest

from app.core.agent_guard import WORKFLOW_ALLOW_LIST, AgentCaller
from app.core.execution_tracer import ExecutionTracer
from app.core.workflow_handlers import (
    CONFIG_MODELS,
    full_diligence_workflow,
    market_scan_workflow,
    portfolio_health_workflow,
    startup_intake_workflow,
)

SID = uuid.uuid4()
COMPANY = {"startup_name": "Acme Robotics", "sector": "robotics", "stage": "series-a", "description": "Warehouse robots"}


def _run(handler, workflow_type, config):
    requests: list[httpx.Request] = []

    def handle(request):
        requests.append(request)
        return httpx.Response(200, json={"path": request.url.path})

    db = AsyncMock()
    db.add = lambda obj: None
    ctx = {"tenant_id": "t", "workflow_id": uuid.uuid4(), "tracer": ExecutionTracer(), "db": db, "auth_token": "tok"}
    caller = AgentCaller(workflow_type=workflow_type, context=ctx, transport=httpx.MockTransport(handle))
    parsed = CONFIG_MODELS[workflow_type].model_validate(config)
    return handler(SID, parsed, caller), requests


def _calls(requests):
    return [(r.method, r.url.host, r.url.path) for r in requests]


async def test_startup_intake_scores_then_drafts_a_memo():
    coro, reqs = _run(startup_intake_workflow, "startup_intake", {"startup_name": "Acme Robotics"})
    result = await coro
    assert _calls(reqs) == [("POST", "screening", f"/v1/startups/{SID}/score"), ("POST", "memo", "/v1/memos")]
    assert json.loads(reqs[1].content) == {"startup_id": str(SID), "startup_name": "Acme Robotics",
                                           "template_type": "ic_brief"}
    assert result["steps_completed"] == 2


async def test_full_diligence_reads_evidence_then_generates_the_ic_memo():
    coro, reqs = _run(full_diligence_workflow, "full_diligence", COMPANY)
    result = await coro
    assert _calls(reqs) == [
        ("POST", "market-intel", f"/v1/market/analyze/{SID}"),
        ("GET", "financial", f"/v1/financial/{SID}/kpis"),
        ("GET", "financial", f"/v1/financial/{SID}/anomalies"),
        ("GET", "risk", f"/v1/risk/{SID}/flags"),
        ("GET", "screening", f"/v1/startups/{SID}/scorecard"),
        ("POST", "memo", "/v1/memos"),
    ]
    assert json.loads(reqs[0].content) == COMPANY
    assert json.loads(reqs[-1].content)["template_type"] == "full_memo"
    assert result["steps_completed"] == 6


async def test_portfolio_health_is_read_only():
    coro, reqs = _run(portfolio_health_workflow, "portfolio_health", {})
    await coro
    assert {r.method for r in reqs} == {"GET"}
    assert [r.url.path for r in reqs] == [f"/v1/financial/{SID}/kpis", f"/v1/financial/{SID}/anomalies",
                                         f"/v1/financial/{SID}/runway", f"/v1/portfolio/{SID}/health"]


async def test_market_scan_analyses_then_reads_competitors_trends_peers():
    coro, reqs = _run(market_scan_workflow, "market_scan", COMPANY)
    await coro
    assert [r.url.path for r in reqs] == [f"/v1/market/analyze/{SID}", f"/v1/market/{SID}/competitors",
                                         f"/v1/market/{SID}/trends", f"/v1/market/{SID}/peers"]


async def test_every_request_carries_the_callers_token():
    coro, reqs = _run(full_diligence_workflow, "full_diligence", COMPANY)
    await coro
    assert {r.headers["authorization"] for r in reqs} == {"Bearer tok"}


def test_each_workflow_uses_exactly_its_allow_list():
    # keeps the allow-lists minimal: nothing listed that the handler does not call
    import asyncio

    used: dict[str, set[str]] = {}
    for wf, handler, config in [("startup_intake", startup_intake_workflow, {"startup_name": "A"}),
                                ("full_diligence", full_diligence_workflow, COMPANY),
                                ("portfolio_health", portfolio_health_workflow, {}),
                                ("market_scan", market_scan_workflow, COMPANY)]:
        coro, reqs = _run(handler, wf, config)
        asyncio.run(coro)
        used[wf] = {(r.method, r.url.host, r.url.path) for r in reqs}
        assert len(used[wf]) == len(WORKFLOW_ALLOW_LIST[wf]), wf


@pytest.mark.parametrize("workflow_type,config", [
    ("startup_intake", {}),                                              # startup_name required
    ("market_scan", {"startup_name": "A", "sector": "x"}),               # stage required
    ("portfolio_health", {"depth": "full"}),                             # unknown key
    ("full_diligence", {**COMPANY, "template_type": "anything"}),        # not a known template
])
def test_invalid_configs_are_rejected(workflow_type, config):
    with pytest.raises(Exception):
        CONFIG_MODELS[workflow_type].model_validate(config)
