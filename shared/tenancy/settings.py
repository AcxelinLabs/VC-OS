"""A tenant's enforcement settings (specs F29-NR-07, NR-15, NR-16).

Read from the IAM-owned ``tenant_settings`` row in the CALLER's tenant-bound session (RLS: only
the current tenant's row is visible; declared grant ``TENANT_SETTINGS_READERS`` in
shared/db/roles.py). Cached per tenant for ``TTL_SECONDS`` — a change takes effect within a minute.

- no settings row → defaults (tenants created before F29)
- the row cannot be read → FAIL CLOSED: ``self_hosted_only`` and web research OFF; counted in
  ``vcos_tenant_policy_reads_total{outcome="error"}`` (alert ``VcosTenantPolicyReadFailing``) and
  not cached, so the next request retries.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from shared.utils.logging import get_logger

logger = get_logger(__name__)
TTL_SECONDS = 60.0
POLICIES = ("default", "self_hosted_only")
_SQL = text("SELECT ai_policy, web_research_enabled, retention_days FROM tenant_settings WHERE tenant_id = :t")


@dataclass(frozen=True)
class TenantPolicy:
    ai_policy: str = "default"
    web_research_enabled: bool = True
    retention_days: int | None = None


DEFAULT = TenantPolicy()
FAIL_CLOSED = TenantPolicy(ai_policy="self_hosted_only", web_research_enabled=False, retention_days=None)
_cache: dict[str, tuple[float, TenantPolicy]] = {}


def clear_cache() -> None:
    _cache.clear()


async def tenant_policy_for(tenant_id: str, db: AsyncSession) -> TenantPolicy:
    from shared.observability.metrics import TENANT_POLICY_READS_TOTAL

    hit = _cache.get(tenant_id)
    if hit and hit[0] > time.monotonic():
        return hit[1]
    try:
        async with db.begin_nested():          # a failed read must not poison the caller's transaction
            row = (await db.execute(_SQL, {"t": tenant_id})).first()
        if row is None:
            policy, outcome = DEFAULT, "no_settings"
        else:
            if row.ai_policy not in POLICIES or not isinstance(row.web_research_enabled, bool):
                raise ValueError("unexpected tenant_settings values")
            policy, outcome = TenantPolicy(ai_policy=row.ai_policy, web_research_enabled=row.web_research_enabled,
                                           retention_days=row.retention_days), "ok"
    except Exception as exc:  # noqa: BLE001 — fail closed, observable (also an unexpected value)
        TENANT_POLICY_READS_TOTAL.labels(outcome="error").inc()
        logger.error("tenant_policy_read_failed", error_type=type(exc).__name__)
        return FAIL_CLOSED
    TENANT_POLICY_READS_TOTAL.labels(outcome=outcome).inc()
    _cache[tenant_id] = (time.monotonic() + TTL_SECONDS, policy)
    return policy
