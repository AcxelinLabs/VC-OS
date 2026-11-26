from enum import StrEnum


class KafkaTopic(StrEnum):
    INGESTION_RAW = "vc.ingestion.raw"
    ENTITY_RESOLVED = "vc.entity.resolved"
    STARTUP_SCORED = "vc.startup.scored"
    PORTFOLIO_ALERT = "vc.portfolio.alert"
    APPROVAL_REQUESTED = "vc.approval.requested"
    WORKFLOW_COMPLETED = "vc.workflow.completed"
    INGESTION_DEADLETTER = "vc.ingestion.deadletter"
    # F02: AI result flagged by the guardrails → approval service creates a review item.
    GUARD_REVIEW_REQUESTED = "vc.guard.review_requested"
    GUARD_DEADLETTER = "vc.guard.deadletter"
    # F02-T05: C4 document quarantined at ingestion → approval creates an admin review item;
    # every human decision is published so the owning service can act on it.
    INGESTION_QUARANTINED = "vc.ingestion.quarantined"
    APPROVAL_DECIDED = "vc.approval.decided"
    APPROVAL_DEADLETTER = "vc.approval.deadletter"
    # F01-T11: a tenant was erased; services drop in-memory state for it (e.g. RAG BM25).
    TENANT_ERASED = "vc.tenant.erased"
    TENANT_DEADLETTER = "vc.tenant.deadletter"
    # F19-NR-19/20: one content-free usage record per model call / paid tool call → weekly
    # per-tenant cost reports (eval service).
    LLM_USAGE = "vc.llm.usage"
    LLM_USAGE_DEADLETTER = "vc.llm.usage.deadletter"
    # F29 administration console
    TENANT_SETTINGS_CHANGED = "vc.tenant.settings_changed"
    NOTIFICATION_REQUESTED = "vc.notification.requested"
    NOTIFICATION_DEADLETTER = "vc.notification.deadletter"
    # F29-NR-16 retention: a document was deleted; services delete what they derived from it
    DOCUMENT_DELETED = "vc.document.deleted"
    DOCUMENT_DEADLETTER = "vc.document.deadletter"
