"""The tenant's AI policy for the model gateway (specs F29-NR-07 → F19-NR-06).

Thin view over :mod:`shared.tenancy.settings` (one cached read per tenant for all enforced
settings). Fail closed: an unreadable setting gives ``self_hosted_only``.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from shared.tenancy.settings import POLICIES, TTL_SECONDS, clear_cache, tenant_policy_for  # noqa: F401


async def ai_policy_for(tenant_id: str, db: AsyncSession) -> str:
    return (await tenant_policy_for(tenant_id, db)).ai_policy
