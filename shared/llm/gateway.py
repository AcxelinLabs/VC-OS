"""Model gateway (specs F19-NR-02…08, NR-11, NR-15…19).

Every guarded model call asks the gateway first: ``decide`` runs the routing policy on the
server-built request context and returns ALLOW(model chain) / DENY / REQUIRE_APPROVAL; ``call``
runs one catalog model through the provider adapter and records tokens and cost (content-free).
The guard (shared/llm/guard/guarded.py) applies F02 checks around it, falls back along the
allowed chain on provider errors (NR-08) and escalates once to the next model on invalid output
(NR-17). Metrics carry no tenant ids; per-tenant cost goes to the usage records (shared/llm/usage.py).
"""

from __future__ import annotations

import time
from functools import lru_cache

from shared.llm.catalog import catalog
from shared.llm.client import LLMRouter, ProviderResult
from shared.llm.policy import Decision, RequestContext, decide, routing_policy
from shared.utils.logging import get_logger
from shared.utils.tracing import get_tracer

logger = get_logger(__name__)
_tracer = get_tracer("vcos.llm.gateway")


class GatewayDenied(Exception):
    """The routing policy refused the request; no model was called. ``reason`` is a code."""

    def __init__(self, reason: str, rule_id: str) -> None:
        super().__init__(reason)
        self.reason, self.rule_id = reason, rule_id


class GatewayApprovalRequired(GatewayDenied):
    """The policy requires a human sign-off (e.g. PARTNER_SIGNOFF) before this task may run.
    Until agent checkpoints exist (F09) the request is refused with this reason."""


DEFAULT_CONTEXT = dict(tenant_id="default-context", roles=("analyst", "partner"), persona="vc_user", tenant_class="vc_firm")


@lru_cache(maxsize=64)
def default_chain(task_type: str) -> tuple[str, ...]:
    """Model chain in the default context (VC analyst + partner, C2) — for callers without a request context."""
    d = decide(RequestContext(task_type=task_type, **DEFAULT_CONTEXT))
    if d.kind != "ALLOW" or not d.chain:
        raise GatewayDenied(d.reason or "NO_RULE", d.rule_id)
    return d.chain


class ModelGateway:
    """Policy + selection in front of the provider adapter. Interface-compatible with LLMRouter
    for ``model_for`` / ``complete`` (default context)."""

    is_gateway = True

    def __init__(self, router: LLMRouter | None = None) -> None:
        self._router = router

    @property
    def router(self) -> LLMRouter:
        if self._router is None:
            from shared.llm.client import llm_router

            self._router = llm_router
        return self._router

    # ------------------------------------------------------------------ decisions
    def decide(self, req: RequestContext) -> Decision:
        from shared.observability import metrics as m

        # OTel span (F19-NR-11): decision attributes only — no prompt, content or user id
        with _tracer.start_as_current_span("llm.gateway.decide") as span:
            d = decide(req)
            span.set_attributes({
                "vcos.tenant_id": req.tenant_id, "vcos.task_type": req.task_type, "vcos.data_class": req.data_class,
                "vcos.persona": req.persona, "vcos.decision": d.kind, "vcos.reason": d.reason or "",
                "vcos.rule_id": d.rule_id or "", "vcos.policy_version": d.policy_version,
                "vcos.provisional": bool(d.provisional), "vcos.chain": list(d.chain),
            })
        m.GATEWAY_DECISIONS_TOTAL.labels(task_type=req.task_type, decision=d.kind.lower(),
                                         reason=d.reason or ("provisional" if d.provisional else "measured")).inc()
        if d.kind != "ALLOW":
            logger.info("gateway_denied", task_type=req.task_type, decision=d.kind, reason=d.reason, rule=d.rule_id,
                        data_class=req.data_class, policy_version=d.policy_version)
        return d

    def require(self, req: RequestContext) -> Decision:
        """``decide`` that raises on DENY / REQUIRE_APPROVAL."""
        d = self.decide(req)
        if d.kind == "REQUIRE_APPROVAL":
            raise GatewayApprovalRequired(d.reason or "APPROVAL_REQUIRED", d.rule_id)
        if d.kind == "DENY":
            raise GatewayDenied(d.reason or "DENIED", d.rule_id)
        return d

    # ------------------------------------------------------------------ calls
    def call(self, model_key: str, prompt: str, *, system: str | None = None, max_tokens: int = 4096,
             json_schema: dict | None = None) -> tuple[ProviderResult, float]:
        """One provider call; returns (result, cost_usd). Platform-level token/cost metrics."""
        from shared.observability import metrics as m

        started = time.monotonic()
        with _tracer.start_as_current_span("llm.gateway.call") as span:
            span.set_attribute("vcos.model", model_key)
            result = self.router.call(model_key, prompt, system=system, max_tokens=max_tokens, json_schema=json_schema)
            model = catalog().get(model_key)
            u = result.usage
            cost = model.cost_usd(u.input_tokens, u.output_tokens, u.cache_write_tokens, u.cache_read_tokens)
            span.set_attributes({"vcos.input_tokens": u.input_tokens, "vcos.output_tokens": u.output_tokens,
                                 "vcos.cache_read_tokens": u.cache_read_tokens, "vcos.cost_usd": cost})
        for kind, n in (("input", u.input_tokens), ("output", u.output_tokens),
                        ("cache_write", u.cache_write_tokens), ("cache_read", u.cache_read_tokens)):
            if n:
                m.LLM_TOKENS_TOTAL.labels(model=model_key, kind=kind).inc(n)
        if cost:
            m.LLM_COST_USD_TOTAL.labels(model=model_key).inc(cost)
        logger.debug("gateway_call", model=model_key, seconds=round(time.monotonic() - started, 3))
        return result, cost

    # ------------------------------------------------------------------ LLMRouter-compatible API
    def model_for(self, task_type) -> str:
        return default_chain(str(getattr(task_type, "value", task_type)))[0]

    def complete(self, task_type, prompt: str, system: str | None = None, max_tokens: int = 4096,
                 json_schema: dict | None = None) -> str:
        return self.call(self.model_for(task_type), prompt, system=system, max_tokens=max_tokens,
                         json_schema=json_schema)[0].text

    @staticmethod
    def policy_version() -> str:
        return routing_policy().version


model_gateway = ModelGateway()
