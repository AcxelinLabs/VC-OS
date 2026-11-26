import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class BaseEvent(BaseModel):
    event_id: uuid.UUID = Field(default_factory=uuid.uuid4)
    tenant_id: str
    occurred_at: datetime = Field(default_factory=datetime.utcnow)


class IngestionRawEvent(BaseEvent):
    """Published when a raw document is successfully ingested."""

    document_id: uuid.UUID
    source_type: str
    source_ref: str
    s3_key: str
    file_type: str


class EntityResolvedEvent(BaseEvent):
    """Published when entity resolution completes for a document."""

    document_id: uuid.UUID
    entity_id: uuid.UUID
    entity_type: str  # startup | founder | investor | round | sector
    canonical_name: str
    confidence: float


class StartupScoredEvent(BaseEvent):
    """Published when a startup is scored."""

    startup_id: uuid.UUID
    composite_score: float
    scorecard_id: uuid.UUID
    dimension_scores: dict[str, float]


class PortfolioAlertEvent(BaseEvent):
    """Published when a portfolio monitoring alert fires."""

    company_id: uuid.UUID
    alert_type: str
    severity: str  # low | medium | high | critical
    detail: dict[str, Any]


class ApprovalRequestedEvent(BaseEvent):
    """A service asks the approval service for a human approval (F07-NR-02, ``vc.approval.requested``).

    Redefined 2026-11-22: the earlier shape (workflow_id, item_type, required_role, free ``context``)
    had no producer or consumer. Only action types the approval service creates by itself are
    allowed; the context is limited to a version, a review flag and content-free reason codes.
    """

    entity_type: Literal["memo"]
    entity_id: uuid.UUID
    action_type: Literal["publish_memo"]
    entity_version: int = Field(ge=1)
    title: str = Field(min_length=1, max_length=300)
    requested_by: str = Field(min_length=1, max_length=255)
    review_required: bool = False
    codes: list[str] = Field(default_factory=list, max_length=50)


class GuardReviewRequestedEvent(BaseEvent):
    """An AI result was flagged by the guardrails and needs human review (F02-NR-03).

    Content-free: identifies the result and carries reason codes only.
    """

    entity_type: str        # startup | risk_assessment | memo | market_analysis | ...
    entity_id: uuid.UUID
    purpose: str
    codes: list[str]
    requested_by: str


class DocumentQuarantinedEvent(BaseEvent):
    """A document contained C4 data (government ids, payment/bank numbers, PHI) and was
    quarantined at ingestion: no text stored, not indexed, never sent to a model (F02-NR-07).

    Content-free: reason codes with counts only.
    """

    document_id: uuid.UUID
    codes: dict[str, int]          # e.g. {"ssn": 2, "phi": 1}
    file_type: str
    source_type: str
    requested_by: str = "vcos-ingestion"


class ApprovalDecidedEvent(BaseEvent):
    """A human decided a review item (approve / reject / revise). Services that own the item's
    entity act on it — e.g. ingestion releases a masked copy of a quarantined document."""

    review_item_id: uuid.UUID
    entity_type: str
    entity_id: uuid.UUID
    action_type: str
    decision: str                  # approved | rejected | revision_requested
    decided_by: str
    # F07-NR-04/05/10: the version the item was raised for (from its context) and the reviewer's
    # comment (used as the reason when a memo returns to draft). Same tenant only.
    entity_version: int | None = None
    comment: str | None = Field(default=None, max_length=2000)


class TenantErasedEvent(BaseEvent):
    """Published after a tenant's stored data was erased (F01-T11). Carries no content."""

    erasure_id: uuid.UUID


class DeadLetterEvent(BaseModel):
    """A message that could not be processed (specs F01-T08, F01-NR-08; SYS-T14).

    Not a ``BaseEvent``: the reason may be that the original had no tenant. ``payload`` is
    the original message (or a short preview if it was not JSON) for operators replaying
    it; the dead-letter topic is internal and never consumed by tenant-facing code.
    """

    event_id: uuid.UUID = Field(default_factory=uuid.uuid4)
    source_topic: str
    reason: str  # missing_tenant_id | schema_invalid | not_a_json_object | processing_failed | ingestion_failed
    tenant_id: str | None = None
    partition: int | None = None
    offset: int | None = None
    attempts: int = 1
    error_type: str | None = None  # exception class name only — messages may contain data
    payload: dict[str, Any] | None = None
    failed_at: datetime = Field(default_factory=datetime.utcnow)


class WorkflowCompletedEvent(BaseEvent):
    """Published when a Temporal workflow finishes."""

    workflow_id: uuid.UUID
    workflow_type: str
    status: str  # completed | failed | cancelled
    result_ref: str | None = None


class UsageRecordedEvent(BaseEvent):
    """One model call or paid tool call (F19-NR-19/20). Content-free: who/what/how much only."""

    kind: Literal["llm", "tool"]
    purpose: str
    task_type: str                  # task type, or the tool kind ("web_search")
    model: str                      # catalog key, e.g. "anthropic:claude-haiku-5-5" / "tavily:search"
    provider: str
    hosting: Literal["api", "self-hosted"]
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    cache_write_tokens: int = Field(default=0, ge=0)
    cache_read_tokens: int = Field(default=0, ge=0)
    calls: int = Field(default=1, ge=1)
    cost_usd: float = Field(default=0.0, ge=0)
    decision: str = "allowed"       # allowed | flagged | failed
    escalated: bool = False
    provisional: bool = False
    policy_version: str | None = None
    user_sub: str | None = None
    workflow_id: str | None = None


class TenantSettingsChangedEvent(BaseEvent):
    """A tenant's settings changed (F29-NR-07). Values only — consumers keep what they need
    (eval: the monthly budget for budget alerts)."""

    version: int = Field(ge=1)
    ai_policy: Literal["default", "self_hosted_only"]
    monthly_budget_usd: float | None = Field(default=None, ge=0)
    web_research_enabled: bool = True
    retention_days: int | None = Field(default=None, ge=1)
    changed_by: str


NOTIFICATION_KINDS = ("review_assigned", "document_quarantined", "budget_threshold", "weekly_cost_report",
                      "role_changed", "user_added")


class NotificationRequestedEvent(BaseEvent):
    """Ask IAM to create an in-app notification (F29-NR-09). No free text: the title comes from a
    fixed template per ``kind`` (IAM), filled only with ``params`` that are numbers/ids/short labels."""

    kind: Literal["review_assigned", "document_quarantined", "budget_threshold", "weekly_cost_report",
                  "role_changed", "user_added", "memo_approved", "memo_returned"]
    recipient_role: Literal["admin", "partner", "analyst", "viewer"] | None = None
    recipient_sub: str | None = None
    entity_id: str | None = None
    params: dict[str, str | int | float] = Field(default_factory=dict)


class DocumentDeletedEvent(BaseEvent):
    """An ingested document was deleted (F29-NR-16). Consumers delete what they derived from it
    (chunks, vectors, keyword index, embedding cache, entity mentions). Ids only."""

    document_id: uuid.UUID
    reason: Literal["retention"] = "retention"

