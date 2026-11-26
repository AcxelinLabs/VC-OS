"""Routing policy engine (specs F19-NR-02…08, NR-15…17).

``decide(request, catalog)`` is a pure function of the request context and the two config files:
first matching rule → ALLOW / DENY / REQUIRE_APPROVAL; no rule → DENY NO_RULE. After ALLOW the
model chain is selected: active models of the task type's classes that may receive the data class
(C3 → self-hosted only), measured-below-floor models dropped, cheapest measured-at-floor first; if
nothing is measured for the task type the class order is kept and the decision is "provisional".
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

from shared.llm.catalog import Catalog, CatalogModel, catalog, config_dir

TenantClass = Literal["vc_firm", "startup"]
Persona = Literal["vc_user", "startup_user", "system", "platform_eval"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class When(_Strict):
    data_class: tuple[str, ...] = ()
    task_type: tuple[str, ...] = ()
    tenant_class: tuple[str, ...] = ()
    persona: tuple[str, ...] = ()
    roles_any: tuple[str, ...] = ()
    roles_none: tuple[str, ...] = ()


class Rule(_Strict):
    id: str
    when: When
    decision: Literal["ALLOW", "DENY", "REQUIRE_APPROVAL"]
    reason: str | None = None


class Policy(_Strict):
    version: str
    quality_floors: dict[str, float] = Field(default_factory=dict)
    task_classes: dict[str, tuple[str, ...]]
    rules: tuple[Rule, ...]


@dataclass(frozen=True)
class RequestContext:
    """Built server-side from the verified token / event envelope — never from a client body."""
    tenant_id: str
    task_type: str
    data_class: str = "C2"
    roles: tuple[str, ...] = ()
    persona: Persona = "vc_user"
    tenant_class: TenantClass = "vc_firm"
    tenant_ai_policy: Literal["default", "self_hosted_only"] = "default"


@dataclass(frozen=True)
class Decision:
    kind: Literal["ALLOW", "DENY", "REQUIRE_APPROVAL"]
    rule_id: str
    reason: str | None
    policy_version: str
    chain: tuple[str, ...] = ()          # catalog model keys, first = chosen, rest = fallback/escalation
    provisional: bool = False            # no measured quality for this task type yet
    notes: tuple[str, ...] = field(default_factory=tuple)


def _matches(when: When, req: RequestContext) -> bool:
    roles = set(req.roles)
    return all([
        not when.data_class or req.data_class in when.data_class,
        not when.task_type or req.task_type in when.task_type,
        not when.tenant_class or req.tenant_class in when.tenant_class,
        not when.persona or req.persona in when.persona,
        not when.roles_any or bool(roles & set(when.roles_any)),
        not when.roles_none or not (roles & set(when.roles_none)),
    ])


def select_chain(policy: Policy, cat: Catalog, req: RequestContext) -> tuple[tuple[str, ...], bool, str | None]:
    """(model chain, provisional, deny reason). The chain only contains models this request may use."""
    classes = policy.task_classes.get(req.task_type)
    if not classes:
        return (), False, "TASK_TYPE_UNKNOWN"
    local_only = req.data_class == "C3" or req.tenant_ai_policy == "self_hosted_only"
    needed = "embedding" if req.task_type == "embedding" else "chat"
    if local_only:
        # every active self-hosted model with the capability — the task's API classes are not allowed
        candidates = [m for m in cat.models if m.status == "active" and m.hosting == "self-hosted"
                      and needed in m.capabilities and req.data_class in m.allowed_data_classes]
    else:
        candidates = [m for c in classes for m in cat.of_class(c)
                      if needed in m.capabilities and req.data_class in m.allowed_data_classes]
    if not candidates:
        return (), False, "NO_MODEL_FOR_DATA_CLASS" if local_only else "NO_ACTIVE_MODEL"
    floor = policy.quality_floors.get(req.task_type)
    measured = [m for m in candidates if req.task_type in m.quality]
    if floor is None or not measured:
        return tuple(m.key for m in candidates), True, None            # provisional: not measured yet
    good = [m for m in candidates if req.task_type in m.quality and m.quality[req.task_type].score >= floor]
    if not good:
        return (), False, "QUALITY_FLOOR_UNMET_SELF_HOSTED" if local_only else "QUALITY_FLOOR_UNMET"
    ordered: list[CatalogModel] = sorted(good, key=lambda m: (m.unit_cost(), m.key))
    return tuple(m.key for m in ordered), False, None


def decide(req: RequestContext, policy: Policy | None = None, cat: Catalog | None = None) -> Decision:
    policy = policy or routing_policy()
    cat = cat or catalog()
    for rule in policy.rules:
        if not _matches(rule.when, req):
            continue
        if rule.decision != "ALLOW":
            return Decision(rule.decision, rule.id, rule.reason, policy.version)
        chain, provisional, deny = select_chain(policy, cat, req)
        if deny:
            return Decision("DENY", rule.id, deny, policy.version)
        return Decision("ALLOW", rule.id, None, policy.version, chain, provisional)
    return Decision("DENY", "default", "NO_RULE", policy.version)


def load_policy(path: Path | None = None) -> Policy:
    return Policy.model_validate(yaml.safe_load((path or config_dir() / "routing-policy.yaml").read_text(encoding="utf-8")))


@lru_cache(maxsize=1)
def routing_policy() -> Policy:
    return load_policy()
