"""F19 model gateway: catalog, routing policy (design §3, approved 2026-11-19), cost-aware
selection, the guard integration, usage records and the no-model-id-in-code rule."""

import ast
import json
from pathlib import Path

import pytest
from pydantic import BaseModel

from shared.llm.catalog import Catalog, load_catalog
from shared.llm.client import ProviderResult, Usage
from shared.llm.gateway import GatewayApprovalRequired, GatewayDenied, ModelGateway
from shared.llm.guard import GuardContext, GuardedLLM, audit
from shared.llm.policy import RequestContext, decide, load_policy
from shared.llm import usage as usage_module

ROOT = Path(__file__).resolve().parents[2]


def ctx(task, **kw):
    return RequestContext(tenant_id=kw.pop("tenant_id", "fund-a"), task_type=task, **kw)


# ------------------------------------------------------------------ catalog
def test_catalog_loads_and_every_price_and_quality_has_a_source():
    cat = load_catalog()
    assert {m.key for m in cat.models} >= {"anthropic:claude-haiku-5-5", "anthropic:claude-sonnet-5-5",
                                           "ollama:llama3.2", "ollama:nomic-embed-text"}
    for m in cat.models:
        for q in m.quality.values():
            assert "evals/" in q.evidence or "fixture" in q.evidence      # measured, never guessed
        if m.hosting == "api":
            assert "C3" not in m.allowed_data_classes                     # owner decision 2026-11-19
    assert cat.tool("tavily:search").price_per_call == 0.008


@pytest.mark.parametrize("patch, message", [
    ({"allowed_data_classes": ["C1", "C2", "C4"]}, "C4"),
    ({"allowed_data_classes": ["C1", "C2", "C3"]}, "C3"),
    ({"key": "anthropic:wrong"}, "key"),
    ({"price": {"input": -1, "output": 1, "cache_write": 1, "cache_read": 1}}, "greater than or equal"),
    ({"surprise": 1}, "Extra inputs"),
])
def test_catalog_validation_refuses_broken_entries(patch, message):
    import yaml

    data = yaml.safe_load((ROOT / "config/llm/models.yaml").read_text(encoding="utf-8"))
    entry = next(m for m in data["models"] if m["key"] == "anthropic:claude-haiku-5-5")
    entry.update(patch)
    with pytest.raises(Exception, match=message):
        Catalog.model_validate(data)


def test_cost_uses_catalog_prices_and_the_long_prompt_tier():
    haiku = load_catalog().get("anthropic:claude-haiku-5-5")
    assert haiku.cost_usd(10_000, 10_000) == pytest.approx((10_000 * 0.10 + 10_000 * 0.50) / 1_000_000)
    assert haiku.cost_usd(100_000, 0) == pytest.approx(0.01)                         # at the threshold: base price
    assert haiku.cost_usd(150_000, 0) == pytest.approx(150_000 * 0.50 / 1_000_000)   # over 100k prompt tokens
    # cache tokens count toward the prompt size and are billed at their own rates
    assert haiku.cost_usd(0, 0, cache_write_tokens=40_000, cache_read_tokens=40_000) == pytest.approx(
        (40_000 * 0.125 + 40_000 * 0.01) / 1_000_000)
    assert haiku.cost_usd(1_000, 0, cache_read_tokens=100_000) == pytest.approx((1_000 * 0.50 + 100_000 * 0.05) / 1_000_000)


# ------------------------------------------------------------------ policy (design §3 rows)
@pytest.mark.parametrize("req, kind, reason", [
    (ctx("analysis", data_class="C4", roles=("partner",)), "DENY", "C4_PROHIBITED"),
    (ctx("analysis", roles=("viewer",)), "DENY", "ROLE_READ_ONLY"),
    (ctx("analysis", roles=()), "DENY", "ROLE_READ_ONLY"),
    (ctx("ic_memo", roles=("analyst",)), "REQUIRE_APPROVAL", "PARTNER_SIGNOFF"),
    (ctx("ic_memo", roles=("partner",)), "ALLOW", None),
    (ctx("complex_reasoning", roles=("analyst",)), "DENY", "NO_RULE"),
    (ctx("ic_memo", tenant_id="startup-sandbox:s1", tenant_class="startup", persona="startup_user",
         roles=("admin",)), "DENY", "PERSONA_FORBIDDEN"),
    (ctx("extraction_precise", persona="system", roles=("service",)), "ALLOW", None),
    (ctx("memo_draft", persona="system", roles=("service",)), "DENY", "NO_RULE"),
    (ctx("embedding", roles=("viewer",)), "ALLOW", None),
    (ctx("made_up_task", roles=("admin",)), "DENY", "NO_RULE"),
])
def test_policy_matrix(req, kind, reason):
    d = decide(req)
    assert (d.kind, d.reason) == (kind, reason)
    assert d.policy_version == load_policy().version


def test_selection_is_the_cheapest_model_measured_at_the_floor():
    d = decide(ctx("analysis", roles=("analyst",)))
    assert d.chain[0] == "anthropic:claude-sonnet-5-5" and not d.provisional        # $2/$10 vs $3/$15, both 1.0
    assert "anthropic:claude-opus-5-5" not in d.chain                               # unmeasured: not chosen
    d = decide(ctx("extraction_precise", roles=("analyst",)))
    assert d.chain[0] == "anthropic:claude-haiku-5-5"                               # 1.0 at $0.10/$0.50
    assert "ollama:llama3.2" not in d.chain                                          # measured 0.444 < 0.95


def test_a_cheaper_model_below_the_floor_is_never_chosen():
    policy = load_policy()
    low = policy.model_copy(update={"quality_floors": {**policy.quality_floors, "analysis": 0.99}})
    assert decide(ctx("analysis", roles=("analyst",)), policy=low).chain[0] == "anthropic:claude-sonnet-5-5"
    high = policy.model_copy(update={"quality_floors": {**policy.quality_floors, "analysis": 1.01}})
    d = decide(ctx("analysis", roles=("analyst",)), policy=high)
    assert (d.kind, d.reason) == ("DENY", "QUALITY_FLOOR_UNMET")


def test_personal_data_goes_to_self_hosted_models_only():
    d = decide(ctx("extraction", data_class="C3", roles=("analyst",)))
    assert d.kind == "ALLOW" and d.chain == ("ollama:llama3.2",) and d.provisional
    d = decide(ctx("extraction_precise", data_class="C3", roles=("analyst",)))       # llama 0.444 < 0.95
    assert (d.kind, d.reason) == ("DENY", "QUALITY_FLOOR_UNMET_SELF_HOSTED")
    d = decide(ctx("analysis", roles=("analyst",), tenant_ai_policy="self_hosted_only"))
    assert (d.kind, d.reason) == ("DENY", "QUALITY_FLOOR_UNMET_SELF_HOSTED")


_FOUNDER = dict(tenant_id="startup-sandbox:s1", tenant_class="startup", persona="startup_user")


def test_a_founder_admin_matches_the_improvement_rule_and_only_measured_models_are_used():
    """The rule allows founder admins; the MODEL is then chosen by measurement only. With llama3.2 measured
    below the floor and no API model measured yet (paid run pending), the request is refused — never
    given to an unmeasured or weaker model (R-LLM-05)."""
    d = decide(ctx("improvement_memo", roles=("admin",), **_FOUNDER))
    assert d.rule_id == "startup-improvement-memo"
    cat, floor = load_catalog(), load_policy().quality_floors["improvement_memo"]
    good = [m.key for m in cat.models if "improvement_memo" in m.quality and m.quality["improvement_memo"].score >= floor]
    if good:
        assert d.kind == "ALLOW" and set(d.chain) <= set(good)
    else:
        assert (d.kind, d.reason) == ("DENY", "QUALITY_FLOOR_UNMET")


@pytest.mark.parametrize("req, kind, reason", [
    # F05: only a founder ADMIN may ask for improvement feedback; nobody else gets this task
    (ctx("improvement_memo", roles=("viewer",), **_FOUNDER), "DENY", "NO_RULE"),
    (ctx("improvement_memo", roles=("analyst",)), "DENY", "NO_RULE"),                  # a VC firm
    (ctx("improvement_memo", roles=("admin",)), "DENY", "NO_RULE"),
    (ctx("memo_draft", roles=("admin",), **_FOUNDER), "DENY", "PERSONA_FORBIDDEN"),    # still no VC tasks
    (ctx("improvement_memo", roles=("admin",), data_class="C4", **_FOUNDER), "DENY", "C4_PROHIBITED"),
])
def test_improvement_memo_routing(req, kind, reason):
    d = decide(req)
    assert (d.kind, d.reason) == (kind, reason)


def test_founder_personal_data_is_never_given_to_a_model_below_the_floor():
    """F05: a deck with personal data (C3) may only go to self-hosted models; one measured below the
    improvement_memo floor is never chosen — the request is refused instead (no quality trade-off)."""
    llama = load_catalog().get("ollama:llama3.2")
    d = decide(ctx("improvement_memo", roles=("admin",), data_class="C3", **_FOUNDER))
    floor = load_policy().quality_floors["improvement_memo"]
    measured = llama.quality.get("improvement_memo")
    if measured is not None and measured.score < floor:
        assert (d.kind, d.reason) == ("DENY", "QUALITY_FLOOR_UNMET_SELF_HOSTED")
    else:
        assert d.kind == "ALLOW" and d.chain == ("ollama:llama3.2",)


def test_unmeasured_task_types_are_provisional_and_keep_the_previous_model_first():
    d = decide(ctx("memo_draft", roles=("analyst",)))
    assert d.provisional and d.chain[0] == "anthropic:claude-sonnet-4-6"
    d = decide(ctx("extraction", roles=("analyst",)))
    assert d.provisional and d.chain[0] == "ollama:llama3.2"


# ------------------------------------------------------------------ guard integration
class _Recorder:
    """Provider adapter double for FAILURE paths (provider errors, invalid output) and to prove
    that a denied request reaches no provider. Success is proven live below (real Ollama)."""

    def __init__(self, replies):
        self.replies, self.calls = list(replies), []

    def call(self, model_key, prompt, system=None, max_tokens=4096, json_schema=None):
        self.calls.append(model_key)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return ProviderResult(reply, Usage(100, 20), model_key)


class Answer(BaseModel):
    company: str


def _guard(replies, roles=("analyst",), tenant="fund-a"):
    rec = _Recorder(replies)
    guard = GuardedLLM(ModelGateway(router=rec)).bind(GuardContext(tenant_id=tenant, purpose="test.gateway",
                                                                   user_sub="u1", roles=roles))
    return guard, rec


@pytest.fixture
def records():
    audits, usages = [], []
    audit.set_audit_sink(audits.append)
    usage_module.set_usage_sink(usages.append)
    yield audits, usages
    audit.set_audit_sink(None)
    usage_module.set_usage_sink(None)


@pytest.mark.parametrize("sub, persona", [("system", "system"), ("system:entity-consumer", "system"),
                                          ("u1", "vc_user"), ("systemic-user", "vc_user")])
def test_consumers_acting_without_a_user_get_the_system_persona(sub, persona):
    assert GuardContext(tenant_id="fund-a", purpose="entity", user_sub=sub).persona == persona


def test_the_entity_consumer_may_run_ner_without_user_roles(records):
    rec = _Recorder(['{"company": "Acme"}'])
    guard = GuardedLLM(ModelGateway(router=rec)).bind(GuardContext(tenant_id="fund-a", purpose="entity",
                                                                   user_sub="system:entity-consumer"))
    assert guard.complete("extraction_precise", "Name it.", untrusted=[guard.untrusted("Acme.")], output=Answer).data
    assert rec.calls == ["anthropic:claude-haiku-5-5"]


def test_a_denied_request_calls_no_model_and_is_audited(records):
    audits, usages = records
    guard, rec = _guard(["never"], roles=("viewer",))
    with pytest.raises(GatewayDenied) as exc:
        guard.complete("analysis", "Summarise.", untrusted=[guard.untrusted("Acme builds robots.")])
    assert exc.value.reason == "ROLE_READ_ONLY" and rec.calls == []
    assert audits[-1]["decision"] == "denied" and audits[-1]["rule"] == "viewer-read-only"
    assert usages == []


def test_analyst_ic_memo_needs_partner_signoff(records):
    guard, rec = _guard(["never"], roles=("analyst",))
    with pytest.raises(GatewayApprovalRequired):
        guard.complete("ic_memo", "Recommend.", untrusted=[guard.untrusted("Acme.")])
    assert rec.calls == []


def test_personal_data_in_context_never_reaches_an_api_model(records):
    guard, rec = _guard(["never"])
    with pytest.raises(GatewayDenied) as exc:
        guard.complete("extraction_precise", "Extract.", untrusted=[guard.untrusted("Contact jane@acme.example")])
    assert exc.value.reason == "QUALITY_FLOOR_UNMET_SELF_HOSTED" and rec.calls == []


def test_provider_failure_falls_back_within_the_allowed_chain(records):
    import httpx

    audits, usages = records
    guard, rec = _guard([httpx.ConnectError("down"), '{"company": "Acme"}'])
    result = guard.complete("extraction_precise", "Name the company.", untrusted=[guard.untrusted("Acme builds robots.")],
                            output=Answer)
    assert result.data.company == "Acme"
    assert rec.calls == ["anthropic:claude-haiku-5-5", "anthropic:claude-sonnet-5-5"]   # both allowed by the policy
    assert audits[-1]["model"] == "anthropic:claude-sonnet-5-5"


def test_invalid_output_escalates_once_to_the_next_tier(records):
    audits, usages = records
    guard, rec = _guard(["not json", '{"company": "Acme"}'])
    result = guard.complete("extraction_precise", "Name the company.", untrusted=[guard.untrusted("Acme.")], output=Answer)
    assert result.retries == 1 and rec.calls == ["anthropic:claude-haiku-5-5", "anthropic:claude-sonnet-5-5"]
    assert audits[-1]["escalated"] is True
    rec_usage = usages[-1]
    assert (rec_usage.input_tokens, rec_usage.output_tokens) == (200, 40)               # both attempts counted
    assert rec_usage.escalated is True and rec_usage.model == "anthropic:claude-sonnet-5-5"


def test_audit_and_usage_records_carry_no_content(records):
    audits, usages = records
    guard, _ = _guard(['{"company": "Unique Corp 7731"}'])
    guard.complete("extraction_precise", "Name the company in this unique-instruction-42.",
                   untrusted=[guard.untrusted("Unique Corp 7731 secret plan")], output=Answer)
    blob = json.dumps(audits) + json.dumps([u.model_dump(mode="json") for u in usages])
    for needle in ("Unique Corp", "7731", "secret plan", "unique-instruction-42"):
        assert needle not in blob
    u = usages[-1]
    assert (u.tenant_id, u.kind, u.model, u.task_type) == ("fund-a", "llm", "anthropic:claude-haiku-5-5", "extraction_precise")
    assert u.cost_usd == pytest.approx((100 * 0.10 + 20 * 0.50) / 1_000_000)


def test_live_ollama_call_records_real_tokens_and_zero_cost(records):
    """Success path on a REAL provider (local Ollama, free): routing → call → usage record."""
    from shared.testing_live import require_ollama

    require_ollama("llama3.2")
    audits, usages = records
    guard = GuardedLLM(ModelGateway()).bind(GuardContext(tenant_id="fund-live", purpose="test.gateway.live",
                                                         user_sub="u1", roles=("analyst",)))
    result = guard.complete("summarize_short", "Summarise in five words.",
                            untrusted=[guard.untrusted("Acme Robotics builds warehouse robots for retailers.")],
                            max_tokens=40)
    assert result.text.strip()
    u = usages[-1]
    assert u.model == "ollama:llama3.2" and u.hosting == "self-hosted" and u.provisional
    assert u.input_tokens > 0 and u.output_tokens > 0 and u.cost_usd == 0.0
    assert audits[-1]["input_tokens"] == u.input_tokens


# ------------------------------------------------------------------ no model ids in code (F19-NR-01)
def test_no_model_id_literals_outside_the_catalog():
    offenders = []
    files = list((ROOT / "shared").rglob("*.py")) + list((ROOT / "services").glob("*/app/**/*.py"))
    for path in files:
        if "tests" in path.parts or "__pycache__" in path.parts:
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and (
                    node.value.startswith(("claude-", "anthropic:claude", "gpt-")) or node.value in {"llama3.2", "nomic-embed-text"}):
                offenders.append(f"{path.relative_to(ROOT)}:{node.lineno} {node.value!r}")
    assert offenders == [], offenders
