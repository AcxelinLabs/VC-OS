"""Database roles (specs F01-T06, requirement F01-NR-04).

- ``vcos_owner`` owns every table and runs migrations. Not a superuser, no BYPASSRLS —
  and because tenant tables use FORCE ROW LEVEL SECURITY, even the owner is filtered.
- ``svc_<service>`` is one login role per service with SELECT/INSERT/UPDATE/DELETE on that
  service's own tables only (plus the explicit cross-service reads below). No DDL, no
  superuser, no BYPASSRLS. Services connect with these roles.
- The Postgres superuser (``POSTGRES_USER``) is used only for container init and by
  ``tools/db/setup_database.py`` to provision roles.

``SERVICE_TABLES`` is checked against every service's models by
``shared/tests/test_db_roles.py`` so a new table cannot ship without a grant.
"""

from __future__ import annotations

OWNER_ROLE = "vcos_owner"
# Tenant erasure (F01-T11): SELECT + DELETE on every tenant table, nothing else, no
# BYPASSRLS. It erases inside a session bound to the TARGET tenant, so RLS still limits
# every statement to that one tenant. Used only by the IAM erasure endpoint.
ERASER_ROLE = "vcos_eraser"
ERASER_PRIVILEGES = "SELECT, DELETE"

SERVICE_TABLES: dict[str, tuple[str, ...]] = {
    "agent-runtime": ("agent_definitions", "execution_traces", "workflows"),
    "approval": ("annotations", "decisions", "review_items"),
    "entity": ("canonical_entities", "entity_mentions"),
    "eval": ("budget_alerts", "eval_datasets", "eval_results", "metric_records", "platform_usage_records",
             "tenant_budgets", "usage_records"),
    "financial": ("financial_anomalies", "financial_snapshots"),
    "iam": ("billing_events", "consent_records", "iam_audit_log", "notification_reads", "notifications",
            "platform_tenants", "quota_reservations", "startup_signup_attempts", "tenant_plans", "tenant_settings"),
    "ingestion": ("connectors", "ingestion_jobs", "raw_documents", "retention_schedules"),
    "market-intel": ("competitors", "market_analyses"),
    "memo": ("memo_templates", "memo_versions", "memos"),
    "portfolio": ("portfolio_alerts", "portfolio_health_scores", "watchlist_configs"),
    "rag": ("document_chunks",),
    "risk": ("risk_assessments", "risk_flags"),
    "screening": ("score_results", "scorecard_templates", "startups"),
}

# Read-only access to another service's table. Both are the Kafka consumers loading the
# ingested document (entity: services/entity/app/consumers/ingestion_consumer.py,
# rag: services/rag/app/consumers/ingestion_consumer.py).
CROSS_SERVICE_READS: dict[str, tuple[str, ...]] = {
    "entity": ("raw_documents",),
    "rag": ("raw_documents",),
    # F04-NR-07: the upload gate checks the founder's consent (IAM-owned, tenant-bound session, RLS)
    "ingestion": ("consent_records",),
}

# F29-NR-07: every service that makes model calls reads its tenant's AI policy from the IAM-owned
# ``tenant_settings`` table, in its own tenant-bound session (RLS: only the current tenant's row),
# through shared/tenancy/ai_policy.py.
TENANT_SETTINGS_READERS: tuple[str, ...] = (
    "agent-runtime", "entity", "eval", "financial", "market-intel", "memo", "portfolio", "rag", "risk", "screening",
)

DML_PRIVILEGES = "SELECT, INSERT, UPDATE, DELETE"


def service_role(service: str) -> str:
    if service not in SERVICE_TABLES:
        raise KeyError(f"unknown service {service!r}")
    return "svc_" + service.replace("-", "_")


def password_env_var(service: str) -> str:
    """Per-service password variable; falls back to VCOS_SVC_DB_PASSWORD."""
    return "VCOS_SVC_DB_PASSWORD_" + service.replace("-", "_").upper()


def table_owner_map() -> dict[str, str]:
    owners: dict[str, str] = {}
    for service, tables in SERVICE_TABLES.items():
        for table in tables:
            if table in owners:
                raise ValueError(f"table {table} mapped to {owners[table]} and {service}")
            owners[table] = service
    return owners
