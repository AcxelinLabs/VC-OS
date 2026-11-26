from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.decision import Decision
from app.core.review_queue import ReviewQueue


class ApprovalGateway:
    """Handles approval, rejection, and revision-request workflows.

    Decision records are immutable (append-only). Each action creates a new
    Decision row and updates the ReviewItem status.
    """

    def __init__(self) -> None:
        self._queue = ReviewQueue()

    async def _resolve(
        self,
        item_id: UUID,
        user_id: str,
        user_roles: list[str],
        decision_value: str,
        comment: str | None,
        override_reason: str | None,
        db: AsyncSession,
        tenant_id: str,
    ) -> Decision:
        item = await self._queue.get_item(item_id, db, tenant_id)
        if item is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Review item not found",
            )
        if item.status != "pending":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Review item is already '{item.status}', cannot decide",
            )

        # Validate user has at least one of the required roles
        item_roles = item.assigned_roles or []
        if item_roles and not (set(user_roles) & set(item_roles)):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User lacks required role to decide on this item",
            )

        # Create immutable decision record
        decision = Decision(
            review_item_id=item.id,
            entity_id=item.entity_id,
            decision=decision_value,
            decided_by=user_id,
            comment=comment,
            override_reason=override_reason,
            tenant_id=tenant_id,
        )
        db.add(decision)

        # Update review item status
        new_status = {
            "approved": "approved",
            "rejected": "rejected",
            "revision_requested": "revision_requested",
        }[decision_value]
        item.status = new_status

        await db.flush()
        await db.refresh(decision)
        return decision

    async def approve(
        self,
        item_id: UUID,
        user_id: str,
        user_roles: list[str],
        comment: str | None,
        db: AsyncSession,
        tenant_id: str,
    ) -> Decision:
        return await self._resolve(
            item_id=item_id,
            user_id=user_id,
            user_roles=user_roles,
            decision_value="approved",
            comment=comment,
            override_reason=None,
            db=db,
            tenant_id=tenant_id,
        )

    async def reject(
        self,
        item_id: UUID,
        user_id: str,
        user_roles: list[str],
        comment: str | None,
        db: AsyncSession,
        tenant_id: str,
    ) -> Decision:
        return await self._resolve(
            item_id=item_id,
            user_id=user_id,
            user_roles=user_roles,
            decision_value="rejected",
            comment=comment,
            override_reason=None,
            db=db,
            tenant_id=tenant_id,
        )

    async def request_revision(
        self,
        item_id: UUID,
        user_id: str,
        user_roles: list[str],
        comment: str | None,
        db: AsyncSession,
        tenant_id: str,
    ) -> Decision:
        return await self._resolve(
            item_id=item_id,
            user_id=user_id,
            user_roles=user_roles,
            decision_value="revision_requested",
            comment=comment,
            override_reason=None,
            db=db,
            tenant_id=tenant_id,
        )
