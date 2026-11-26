"""Audit log helpers.

``write_audit_log`` persists a single AuditLog row.
``query_audit_logs`` returns paginated, filtered log entries for the caller's tenant.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.utils.logging import get_logger

from app.models.audit_log import AuditLog

logger = get_logger(__name__)


async def write_audit_log(
    db: AsyncSession,
    tenant_id: str,
    user_id: str,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> AuditLog:
    """Create and persist an AuditLog entry.

    Failures are caught and logged — we never want an audit-log write to break
    the primary request path.
    """
    entry = AuditLog(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        ip_address=ip_address,
        user_agent=user_agent,
        metadata_json=metadata or {},
    )
    try:
        db.add(entry)
        await db.flush()  # flush so the row gets its created_at; session commit happens upstream
        logger.info(
            "audit_log_written",
            tenant_id=tenant_id,
            user_id=user_id,
            action=action,
            resource_type=resource_type,
        )
    except Exception as exc:  # noqa: BLE001
        logger.error(
            "audit_log_write_failed",
            error=str(exc),
            tenant_id=tenant_id,
            action=action,
        )
        await db.rollback()
        raise

    return entry


async def query_audit_logs(
    db: AsyncSession,
    tenant_id: str,
    page: int = 1,
    page_size: int = 20,
    user_id: str | None = None,
    action_prefix: str | None = None,
    resource_type: str | None = None,
) -> tuple[list[AuditLog], int]:
    """Return a page of AuditLog rows matching the given filters.

    Parameters
    ----------
    db:
        Active async DB session.
    tenant_id:
        Mandatory tenant scope — results are always filtered to this tenant.
    page / page_size:
        1-indexed pagination (page_size capped at 100 by the API layer).
    user_id:
        Optional exact match on the user_id column.
    action_prefix:
        Optional prefix filter on the action column (e.g. ``"auth."``).
    resource_type:
        Optional exact match on resource_type.

    Returns
    -------
    (items, total):
        ``items`` — the requested page of AuditLog ORM objects.
        ``total`` — total matching rows (for pagination metadata).
    """
    page = max(1, page)
    page_size = min(max(1, page_size), 100)
    offset = (page - 1) * page_size

    # Base query — always scope to tenant
    base_query = select(AuditLog).where(AuditLog.tenant_id == tenant_id)

    if user_id:
        base_query = base_query.where(AuditLog.user_id == user_id)

    if action_prefix:
        base_query = base_query.where(AuditLog.action.like(f"{action_prefix}%"))

    if resource_type:
        base_query = base_query.where(AuditLog.resource_type == resource_type)

    # Count total matching rows
    count_query = select(func.count()).select_from(base_query.subquery())
    total_result = await db.execute(count_query)
    total: int = total_result.scalar_one()

    # Fetch the requested page
    page_query = (
        base_query.order_by(AuditLog.created_at.desc())
        .offset(offset)
        .limit(page_size)
    )
    result = await db.execute(page_query)
    items = list(result.scalars().all())

    logger.debug(
        "audit_logs_queried",
        tenant_id=tenant_id,
        total=total,
        page=page,
        page_size=page_size,
    )
    return items, total
