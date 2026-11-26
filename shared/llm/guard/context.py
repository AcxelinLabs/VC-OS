"""Guard request context and prompt parts (specs F02-T03)."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class GuardContext:
    """Who is asking and why. ``tenant_id`` comes from the verified token or event envelope."""

    tenant_id: str
    purpose: str            # e.g. "screening.score", "risk.contract", "memo.section"
    user_sub: str = "system"
    workflow_id: str | None = None
    # F19 routing context — from the verified token (roles) or the service itself ("system").
    roles: tuple[str, ...] = ()
    tenant_ai_policy: str = "default"       # "self_hosted_only" restricts to local models (F19-NR-06)
    web_research_enabled: bool = True       # tenant setting (F29-NR-15); False: no web search is sent
    persona_override: str | None = None     # "platform_eval" for operator evaluation runs

    def __post_init__(self) -> None:
        if not self.tenant_id:
            raise ValueError("GuardContext requires a tenant_id")
        if not self.purpose:
            raise ValueError("GuardContext requires a purpose")

    @property
    def tenant_class(self) -> str:
        from shared.auth.jwt_policy import tenant_class_of

        return str(tenant_class_of(self.tenant_id).value)

    @property
    def persona(self) -> str:
        if self.persona_override:
            return self.persona_override
        # event consumers / jobs act without a user: "system" or "system:<component>"
        # (e.g. "system:entity-consumer"); fixed 2026-11-19 — only "system" matched before.
        if self.user_sub == "system" or (self.user_sub or "").startswith("system:"):
            return "system"
        return "startup_user" if self.tenant_class == "startup" else "vc_user"


@dataclass(frozen=True)
class Untrusted:
    """Content NOT authored by VC-OS (documents, web pages, user text, model output).

    It is always sent as delimited data in the user turn, never in the system prompt
    (F02-NR-02), and always carries the tenant it belongs to (F02-NR-09).
    """

    text: str
    tenant_id: str
    source: str = "document"   # document | web | user | record | model_output
    ref: str | None = None     # document / chunk id, for citations and audit


@dataclass
class Finding:
    """A guard observation. ``code`` is a reason code; never contains content."""

    guard: str          # injection | pii | c4 | tenant | leakage | output
    code: str
    count: int = 1
    ref: str | None = None


@dataclass
class GuardResult:
    text: str
    data: object | None = None
    findings: list[Finding] = field(default_factory=list)
    review_required: bool = False
    retries: int = 0

    def codes(self) -> list[str]:
        return sorted({f"{f.guard}:{f.code}" for f in self.findings})
