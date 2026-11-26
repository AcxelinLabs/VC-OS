from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.annotation import Annotation


class AnnotationService:
    """Add and retrieve annotations (comments, edits, suggestions) on review items."""

    async def add_annotation(
        self,
        review_item_id: UUID,
        author_id: str,
        content: str,
        annotation_type: str,
        db: AsyncSession,
        tenant_id: str,
    ) -> Annotation:
        annotation = Annotation(
            review_item_id=review_item_id,
            author_id=author_id,
            content=content,
            annotation_type=annotation_type,
            tenant_id=tenant_id,
        )
        db.add(annotation)
        await db.flush()
        await db.refresh(annotation)
        return annotation

    async def get_annotations(
        self,
        review_item_id: UUID,
        db: AsyncSession,
        tenant_id: str,
    ) -> list[Annotation]:
        stmt = (
            select(Annotation)
            .where(
                Annotation.review_item_id == review_item_id,
                Annotation.tenant_id == tenant_id,
            )
            .order_by(Annotation.created_at.asc())
        )
        result = await db.execute(stmt)
        return list(result.scalars().all())
