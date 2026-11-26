from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.decision import Decision


class DecisionHistory:
    """Query historical decisions and compute analytics."""

    async def get_decisions_for_entity(
        self,
        entity_id: UUID,
        db: AsyncSession,
        tenant_id: str,
    ) -> list[Decision]:
        stmt = (
            select(Decision)
            .where(
                Decision.entity_id == entity_id,
                Decision.tenant_id == tenant_id,
            )
            .order_by(Decision.decided_at.desc())
        )
        result = await db.execute(stmt)
        return list(result.scalars().all())

    async def get_override_rate(
        self,
        db: AsyncSession,
        tenant_id: str,
        days: int = 30,
    ) -> float:
        """Return the percentage of decisions that are overrides (have override_reason set).

        Returns 0.0 if no decisions exist in the window.
        """
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)

        total_stmt = (
            select(func.count())
            .select_from(Decision)
            .where(
                Decision.tenant_id == tenant_id,
                Decision.decided_at >= cutoff,
            )
        )
        total_result = await db.execute(total_stmt)
        total = total_result.scalar() or 0

        if total == 0:
            return 0.0

        override_stmt = (
            select(func.count())
            .select_from(Decision)
            .where(
                Decision.tenant_id == tenant_id,
                Decision.decided_at >= cutoff,
                Decision.override_reason.isnot(None),
                Decision.override_reason != "",
            )
        )
        override_result = await db.execute(override_stmt)
        overrides = override_result.scalar() or 0

        return (overrides / total) * 100.0
