"""Agent guard for workflow → service calls (specs F02-T10, F02-NR-10/NR-11, design §4).

Before (inventory §7, 2026-11-15) workflows called sibling services with no Authorization
header, at a base URL taken from the request body (``config["service_base_url"]`` — an SSRF
vector), and could call any path. Now every call goes through :class:`AgentCaller`:

* **Fixed destinations.** Service base URLs come from deployment configuration
  (``<SERVICE>_SERVICE_URL``), never from the request.
* **Allow-list per workflow type.** Each workflow may call only the endpoints listed in
  :data:`WORKFLOW_ALLOW_LIST`; anything else is blocked, traced and counted.
* **Caller's token.** The initiating user's bearer token is forwarded, so every service
  applies its own RBAC/ABAC and tenancy (never a service super-token). No token → blocked.
* **No privileged actions.** Approve / reject / publish / send / delete / export /
  acknowledge and every call to the approval service are blocked for agents even if someone
  adds them to an allow-list — those need a human (F02-NR-11).
* Path parameters must be UUIDs (no path injection). Response bodies are not logged.
"""

from __future__ import annotations

import logging
import os
import re
import time
import uuid
from dataclasses import dataclass

import httpx
from prometheus_client import Counter

from app.core.execution_tracer import ExecutionTracer

_security_log = logging.getLogger("vcos.security")

AGENT_CALLS_TOTAL = Counter(
    "vcos_agent_calls_total",
    "Agent-runtime calls to sibling services by workflow type, endpoint and decision.",
    ["workflow_type", "endpoint", "decision"],   # decision: allowed | blocked | failed
)

# service → env var holding its base URL (compose DNS default)
SERVICE_ENV = {
    "screening": "SCREENING_SERVICE_URL",
    "memo": "MEMO_SERVICE_URL",
    "financial": "FINANCIAL_SERVICE_URL",
    "risk": "RISK_SERVICE_URL",
    "market-intel": "MARKET_INTEL_SERVICE_URL",
    "portfolio": "PORTFOLIO_SERVICE_URL",
    "approval": "APPROVAL_SERVICE_URL",
}


@dataclass(frozen=True)
class Endpoint:
    service: str
    method: str          # GET | POST
    path: str            # template, e.g. "/v1/financial/{startup_id}/kpis"


# Every endpoint an agent may ever call. Keys are stable names used in traces and metrics.
ENDPOINTS: dict[str, Endpoint] = {
    "screening.score": Endpoint("screening", "POST", "/v1/startups/{startup_id}/score"),
    "screening.scorecard": Endpoint("screening", "GET", "/v1/startups/{startup_id}/scorecard"),
    "memo.generate": Endpoint("memo", "POST", "/v1/memos"),
    "financial.kpis": Endpoint("financial", "GET", "/v1/financial/{startup_id}/kpis"),
    "financial.anomalies": Endpoint("financial", "GET", "/v1/financial/{startup_id}/anomalies"),
    "financial.runway": Endpoint("financial", "GET", "/v1/financial/{startup_id}/runway"),
    "risk.flags": Endpoint("risk", "GET", "/v1/risk/{startup_id}/flags"),
    "market.analyze": Endpoint("market-intel", "POST", "/v1/market/analyze/{startup_id}"),
    "market.competitors": Endpoint("market-intel", "GET", "/v1/market/{startup_id}/competitors"),
    "market.trends": Endpoint("market-intel", "GET", "/v1/market/{startup_id}/trends"),
    "market.peers": Endpoint("market-intel", "GET", "/v1/market/{startup_id}/peers"),
    "portfolio.health": Endpoint("portfolio", "GET", "/v1/portfolio/{startup_id}/health"),
}

WORKFLOW_ALLOW_LIST: dict[str, frozenset[str]] = {
    "startup_intake": frozenset({"screening.score", "memo.generate"}),
    "full_diligence": frozenset({"market.analyze", "financial.kpis", "financial.anomalies", "risk.flags",
                                 "screening.scorecard", "memo.generate"}),
    "portfolio_health": frozenset({"financial.kpis", "financial.anomalies", "financial.runway", "portfolio.health"}),
    "market_scan": frozenset({"market.analyze", "market.competitors", "market.trends", "market.peers"}),
}

# Actions that change state in a way that needs a human decision (F02-NR-11).
_PRIVILEGED_PATH = re.compile(r"(?i)/(approve|reject|revise|publish|send|delete|export|acknowledge|transfer|pay)\b")
_PRIVILEGED_SERVICES = frozenset({"approval"})


class AgentActionBlocked(Exception):
    """The agent guard refused a call. ``code`` is a reason code (no content)."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def is_privileged(endpoint: Endpoint) -> bool:
    return (endpoint.service in _PRIVILEGED_SERVICES or endpoint.method == "DELETE"
            or bool(_PRIVILEGED_PATH.search(endpoint.path)))


def service_url(service: str) -> str:
    env = SERVICE_ENV[service]
    return os.getenv(env, f"http://{service}:8000").rstrip("/")


class AgentCaller:
    """Makes the guarded calls for ONE workflow run."""

    def __init__(self, *, workflow_type: str, context: dict, transport: httpx.AsyncBaseTransport | None = None,
                 timeout: float = 120.0) -> None:
        self.workflow_type = workflow_type
        self.context = context
        self._transport = transport
        self._timeout = timeout

    async def call(self, endpoint_key: str, agent_name: str, step_index: int, *,
                   path_params: dict | None = None, json_body: dict | None = None) -> dict:
        tracer: ExecutionTracer = self.context["tracer"]
        endpoint = ENDPOINTS.get(endpoint_key)
        try:
            url = self._authorise(endpoint_key, endpoint, path_params or {})
        except AgentActionBlocked as blocked:
            AGENT_CALLS_TOTAL.labels(self.workflow_type, endpoint_key if endpoint else "unknown", "blocked").inc()
            _security_log.warning("agent_call_blocked tenant=%s workflow=%s type=%s endpoint=%s code=%s",
                                  self.context["tenant_id"], self.context["workflow_id"], self.workflow_type,
                                  endpoint_key if endpoint else "unknown", blocked.code)
            await self._trace(tracer, agent_name, step_index, "blocked", endpoint_key, f"blocked:{blocked.code}", 0)
            raise

        headers = {"Authorization": f"Bearer {self.context['auth_token']}",
                   "X-Workflow-Id": str(self.context["workflow_id"])}
        start = time.monotonic()
        try:
            async with httpx.AsyncClient(timeout=self._timeout, transport=self._transport,
                                         follow_redirects=False) as client:
                resp = await client.request(endpoint.method, url, headers=headers,
                                            json=json_body if endpoint.method != "GET" else None)
            resp.raise_for_status()
            result = resp.json()
        except Exception as exc:
            AGENT_CALLS_TOTAL.labels(self.workflow_type, endpoint_key, "failed").inc()
            status_code = getattr(getattr(exc, "response", None), "status_code", None)
            await self._trace(tracer, agent_name, step_index, "error", endpoint_key,
                              f"{type(exc).__name__}" + (f" status={status_code}" if status_code else ""),
                              int((time.monotonic() - start) * 1000))
            raise
        AGENT_CALLS_TOTAL.labels(self.workflow_type, endpoint_key, "allowed").inc()
        await self._trace(tracer, agent_name, step_index, "tool_call", endpoint_key, f"status={resp.status_code}",
                          int((time.monotonic() - start) * 1000))
        return result

    def _authorise(self, key: str, endpoint: Endpoint | None, path_params: dict) -> str:
        if endpoint is None:
            raise AgentActionBlocked("unknown_endpoint")
        if is_privileged(endpoint):
            raise AgentActionBlocked("privileged_action")
        if key not in WORKFLOW_ALLOW_LIST.get(self.workflow_type, frozenset()):
            raise AgentActionBlocked("not_on_allow_list")
        if not self.context.get("auth_token"):
            raise AgentActionBlocked("no_caller_token")
        clean = {}
        for name, value in path_params.items():
            try:
                clean[name] = str(uuid.UUID(str(value)))
            except ValueError:
                raise AgentActionBlocked("invalid_path_parameter") from None
        try:
            path = endpoint.path.format(**clean)
        except KeyError:
            raise AgentActionBlocked("missing_path_parameter") from None
        return service_url(endpoint.service) + path

    async def _trace(self, tracer, agent_name, step_index, action, endpoint_key, outcome, duration_ms) -> None:
        endpoint = ENDPOINTS.get(endpoint_key)
        summary = f"{endpoint.method} {endpoint.service}:{endpoint.path}" if endpoint else f"unknown:{endpoint_key[:64]}"
        await tracer.record_step(
            workflow_id=self.context["workflow_id"], agent_name=agent_name, step_index=step_index, action=action,
            input_summary=summary, output_summary=outcome, tokens_used=0, duration_ms=duration_ms,
            tenant_id=self.context["tenant_id"], db=self.context["db"],
        )
