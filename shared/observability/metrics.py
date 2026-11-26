"""Prometheus metrics for AI guardrails and web search (specs F02-NR-12, F21, F28-NR-13).

Every service already exposes ``/metrics`` (prometheus-fastapi-instrumentator uses the
default registry), so these counters are scraped with no extra wiring.

Label rules: bounded, content-free values only — purpose, operation, decision, guard,
reason code, provider, status. Never tenant ids, user ids, prompts or document text
(rule R-PII-01: no personal data in metric labels; tenant ids would also make the
series count unbounded). Per-tenant detail lives in the content-free audit log.
"""

from __future__ import annotations

from prometheus_client import Counter, Gauge, Histogram

GUARD_CALLS_TOTAL = Counter(
    "vcos_guard_calls_total",
    "Guarded model calls by outcome.",
    ["purpose", "operation", "decision"],   # decision: allowed | flagged | blocked | failed
)
GUARD_FINDINGS_TOTAL = Counter(
    "vcos_guard_findings_total",
    "Guard findings by guard and reason code (counts of occurrences).",
    ["purpose", "guard", "code"],
)
GUARD_REVIEW_REQUIRED_TOTAL = Counter(
    "vcos_guard_review_required_total",
    "Guarded calls whose result must be reviewed by a human.",
    ["purpose"],
)
GUARD_OUTPUT_RETRIES_TOTAL = Counter(
    "vcos_guard_output_retries_total",
    "Structured-output retries (invalid first answer).",
    ["purpose"],
)
LLM_CALL_SECONDS = Histogram(
    "vcos_llm_call_seconds",
    "Latency of guarded model calls, including retries.",
    ["purpose", "operation", "model"],
    buckets=(0.1, 0.25, 0.5, 1, 2, 5, 10, 20, 40, 80),
)
WEB_SEARCH_TOTAL = Counter(
    "vcos_web_search_total",
    "Web searches by provider, purpose and status (ok | no_results | unavailable:<reason>).",
    ["provider", "purpose", "status"],
)
DOCUMENTS_QUARANTINED_TOTAL = Counter(
    "vcos_documents_quarantined_total",
    "Documents quarantined at ingestion because they contain C4 data (F02-NR-07).",
    ["source_type", "file_type"],
)
QUARANTINE_DECISIONS_TOTAL = Counter(
    "vcos_quarantine_decisions_total",
    "Admin decisions on quarantined documents (released_masked | kept | release_failed).",
    ["decision"],
)

# ---------------------------------------------------------------- F19 model gateway + usage
# Platform-level only (no tenant ids in labels); per-tenant cost is in the usage records.
GATEWAY_DECISIONS_TOTAL = Counter(
    "vcos_gateway_decisions_total",
    "Routing-policy decisions (allow | deny | require_approval) with the reason or measured/provisional.",
    ["task_type", "decision", "reason"],
)
GATEWAY_FALLBACKS_TOTAL = Counter(
    "vcos_gateway_fallbacks_total",
    "Provider failures answered by the next model of the same allowed chain (F19-NR-08).",
    ["task_type"],
)
GATEWAY_ESCALATIONS_TOTAL = Counter(
    "vcos_gateway_escalations_total",
    "Invalid output retried once on the next model of the allowed chain (F19-NR-17).",
    ["task_type"],
)
LLM_TOKENS_TOTAL = Counter(
    "vcos_llm_tokens_total",
    "Model tokens by catalog model and kind (input | output | cache_write | cache_read).",
    ["model", "kind"],
)
LLM_COST_USD_TOTAL = Counter(
    "vcos_llm_cost_usd_total",
    "Model cost in USD from catalog prices (commercial models; self-hosted cost 0).",
    ["model"],
)
TOOL_COST_USD_TOTAL = Counter(
    "vcos_tool_cost_usd_total",
    "Paid agent-tool cost in USD (e.g. web search) from catalog prices.",
    ["tool"],
)
USAGE_RECORDS_PUBLISHED_TOTAL = Counter(
    "vcos_usage_records_published_total",
    "Usage records handed to Kafka for per-tenant cost reports.",
    ["kind"],
)
USAGE_RECORDS_DROPPED_TOTAL = Counter(
    "vcos_usage_records_dropped_total",
    "Usage records that could not be published (cost reports would miss them).",
    ["reason"],
)

# ── F29 administration console (labels: operation / kind / outcome only — never tenant or user ids) ──
KEYCLOAK_ADMIN_CALLS_TOTAL = Counter(
    "vcos_keycloak_admin_calls_total",
    "Keycloak Admin REST calls made by the IAM service, by operation and outcome.",
    ["op", "outcome"],
)
ADMIN_ACTIONS_TOTAL = Counter(
    "vcos_admin_actions_total",
    "Administration actions (user, settings, tenant registry) by action and outcome.",
    ["action", "outcome"],
)
NOTIFICATIONS_CREATED_TOTAL = Counter(
    "vcos_notifications_created_total",
    "In-app notifications created, by kind.",
    ["kind"],
)
BUDGET_ALERTS_TOTAL = Counter(
    "vcos_budget_alerts_total",
    "Tenant monthly AI budget thresholds reached (soft alerts, F29 D5), by threshold percent.",
    ["threshold"],
)
TENANT_POLICY_READS_TOTAL = Counter(
    "vcos_tenant_policy_reads_total",
    "Reads of a tenant's AI policy for the model gateway (ok | no_settings | error → fail closed).",
    ["outcome"],
)
RETENTION_RUNS_TOTAL = Counter(
    "vcos_retention_runs_total",
    "Retention job runs per tenant schedule (ok | error), F29-NR-16.",
    ["outcome"],
)
RETENTION_DOCUMENTS_DELETED_TOTAL = Counter(
    "vcos_retention_documents_deleted_total",
    "Documents deleted because their tenant's retention period passed (F29-NR-16).",
)
DOCUMENT_DERIVATIVES_DELETED_TOTAL = Counter(
    "vcos_document_derivatives_deleted_total",
    "Data derived from deleted documents removed by consumers, by store (chunks | vectors | bm25 | cache | mentions | entities).",
    ["store"],
)
KAFKA_CONSUMER_CONNECTED = Gauge(
    "vcos_kafka_consumer_connected",
    "1 while a service's Kafka consumer for the topic is connected, 0 while it is (re)trying to connect.",
    ["topic"],
)

# ---- F07 memo approval and export -------------------------------------------------------------
MEMO_APPROVAL_TRANSITIONS_TOTAL = Counter(
    "vcos_memo_approval_transitions_total",
    "Memo status changes (submitted | approved | rejected | revision_requested | new_draft).",
    ["transition"],
)
MEMO_DECISIONS_IGNORED_TOTAL = Counter(
    "vcos_memo_decisions_ignored_total",
    "Approval decisions for memos that were NOT applied (not_found | not_pending | version_mismatch | unknown_decision).",
    ["reason"],
)
MEMO_EXPORTS_TOTAL = Counter(
    "vcos_memo_exports_total",
    "Memo exports by format (md | pdf | json) and outcome (ok | error).",
    ["format", "outcome"],
)
# Series exist at 0 from start-up: a counter first created by its first failure starts at 1, and
# increase() then never sees the change, so the first real failure would not alert (found by the
# real-Prometheus check, 2026-11-22).
for _fmt in ("md", "pdf", "json"):
    for _outcome in ("ok", "error"):
        MEMO_EXPORTS_TOTAL.labels(format=_fmt, outcome=_outcome)
for _reason in ("not_found", "not_pending", "version_mismatch", "unknown_decision"):
    MEMO_DECISIONS_IGNORED_TOTAL.labels(reason=_reason)
# ---- F30 document protection (owner decisions D7/D8, 2026-11-22) -----------------------------
RAG_DELETES_REFUSED_TOTAL = Counter(
    "vcos_rag_deletes_refused_total",
    "RAG document deletions refused (startup_workspace | policy_document).",
    ["reason"],
)
for _reason in ("startup_workspace", "policy_document"):
    RAG_DELETES_REFUSED_TOTAL.labels(reason=_reason)
# ---- F04 startup identity -------------------------------------------------------------------
STARTUP_ONBOARDING_TOTAL = Counter(
    "vcos_startup_onboarding_total",
    "Founder onboarding attempts by outcome (created | rate_limited | already_has_workspace | no_consent | failed).",
    ["outcome"],
)
for _outcome in ("created", "rate_limited", "already_has_workspace", "no_consent", "failed"):
    STARTUP_ONBOARDING_TOTAL.labels(outcome=_outcome)
EMAILS_SENT_TOTAL = Counter(
    "vcos_emails_sent_total",
    "Transactional e-mails by template and outcome (ok | error).",
    ["template", "outcome"],
)
UPLOADS_REFUSED_TOTAL = Counter(
    "vcos_uploads_refused_total",
    "Uploads refused before ingestion (file_type | too_large | no_consent | malware | scan_unavailable).",
    ["reason"],
)
# F06 founder quota (reserve / commit / release) and billing webhooks. Labels carry no tenant id.
QUOTA_DECISIONS_TOTAL = Counter(
    "vcos_quota_decisions_total",
    "Founder quota decisions by action and outcome (reserved | exhausted | committed | released).",
    ["action", "outcome"],
)
for _outcome in ("reserved", "exhausted", "committed", "released"):
    QUOTA_DECISIONS_TOTAL.labels(action="improvement_memo", outcome=_outcome)
BILLING_WEBHOOKS_TOTAL = Counter(
    "vcos_billing_webhooks_total",
    "Stripe webhook deliveries by outcome (processed | duplicate | ignored | bad_signature | error).",
    ["outcome"],
)
for _outcome in ("processed", "duplicate", "ignored", "bad_signature", "error"):
    BILLING_WEBHOOKS_TOTAL.labels(outcome=_outcome)
# F05 founder improvement memos. outcome: generated | refused_policy | no_evidence | failed
IMPROVEMENT_MEMOS_TOTAL = Counter(
    "vcos_improvement_memos_total",
    "Founder improvement-memo requests by outcome (generated | refused_policy | quota_exhausted | no_evidence | failed).",
    ["outcome"],
)
for _outcome in ("generated", "refused_policy", "quota_exhausted", "no_evidence", "failed"):
    IMPROVEMENT_MEMOS_TOTAL.labels(outcome=_outcome)
IMPROVEMENT_SUGGESTIONS_DROPPED_TOTAL = Counter(
    "vcos_improvement_suggestions_dropped_total",
    "Improvement-memo points dropped because they named no excerpt (or no slide/page) of the founder's documents.",
)
# Owner decision 2026-11-23: every upload is scanned by ClamAV before it is stored or parsed.
# outcome: clean | infected | error (scanner unreachable / refused the stream → upload refused, fail closed)
ANTIVIRUS_SCANS_TOTAL = Counter(
    "vcos_antivirus_scans_total",
    "Virus scans of uploaded documents by outcome (clean | infected | error).",
    ["outcome"],
)
for _outcome in ("clean", "infected", "error"):
    ANTIVIRUS_SCANS_TOTAL.labels(outcome=_outcome)
DOCUMENT_VERSIONS_SUPERSEDED_TOTAL = Counter(
    "vcos_document_versions_superseded_total",
    "Document versions replaced by a newer version in the RAG index (chunks kept, no longer retrieved).",
)
DOCUMENT_DELETIONS_REFUSED_TOTAL = Counter(
    "vcos_document_deletions_refused_total",
    "Deletion events for startup-workspace documents that consumers refused (F30-NR-21).",
    ["service"],
)
APPROVAL_ITEMS_CREATED_TOTAL = Counter(
    "vcos_approval_items_created_total",
    "Review items created by the approval service from events, by action type.",
    ["action_type"],
)
