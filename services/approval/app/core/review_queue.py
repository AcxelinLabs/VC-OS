from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.review_item import ReviewItem
from app.schemas.review_item import ReviewItemCreate


class ReviewQueue:
    """Manages the review queue: creation, querying, and expiration of review items."""

    async def create_item(
        self,
        data: ReviewItemCreate,
        db: AsyncSession,
        tenant_id: str,
    ) -> ReviewItem:
        item = ReviewItem(
            entity_id=data.entity_id,
            entity_type=data.entity_type,
            action_type=data.action_type,
            status="pending",
            priority=data.priority,
            title=data.title,
            description=data.description,
            context_json=data.context_json,
            assigned_roles=data.assigned_roles,
            assigned_to=data.assigned_to,
            requested_by=data.requested_by,
            expires_at=data.expires_at,
            tenant_id=tenant_id,
        )
        db.add(item)
        await db.flush()
        await db.refresh(item)
        return item

    async def get_queue(
        self,
        db: AsyncSession,
        tenant_id: str,
        roles: list[str],
        status: str = "pending",
        page: int = 1,
        page_size: int = 20,
    ) -> list[ReviewItem]:
        """Return review items filtered by status and role intersection, ordered by priority."""
        page = max(1, page)
        page_size = min(max(1, page_size), 100)
        offset = (page - 1) * page_size

        stmt = (
            select(ReviewItem)
            .where(
                ReviewItem.tenant_id == tenant_id,
                ReviewItem.status == status,
            )
            .order_by(ReviewItem.priority.asc(), ReviewItem.created_at.asc())
            .offset(offset)
            .limit(page_size)
        )
        result = await db.execute(stmt)
        items = list(result.scalars().all())

        # Filter by role intersection (assigned_roles stored as JSON list)
        filtered = []
        for item in items:
            item_roles = item.assigned_roles or []
            if set(roles) & set(item_roles):
                filtered.append(item)

        return filtered

    async def get_item(
        self,
        item_id: UUID,
        db: AsyncSession,
        tenant_id: str,
    ) -> ReviewItem | None:
        stmt = select(ReviewItem).where(
            ReviewItem.id == item_id,
            ReviewItem.tenant_id == tenant_id,
        )
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def expire_stale_items(
        self,
        db: AsyncSession,
        tenant_id: str,
    ) -> int:
        """Mark pending items past their expires_at as expired. Returns count of expired items."""
        now = datetime.now(timezone.utc)
        stmt = (
            update(ReviewItem)
            .where(
                ReviewItem.tenant_id == tenant_id,
                ReviewItem.status == "pending",
                ReviewItem.expires_at.isnot(None),
                ReviewItem.expires_at < now,
            )
            .values(status="expired")
        )
        result = await db.execute(stmt)
        return result.rowcount
