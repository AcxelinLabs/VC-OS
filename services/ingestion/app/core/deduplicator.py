"""SHA-256 content-hash deduplication."""
from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.utils.logging import get_logger
from app.models.raw_document import RawDocument

logger = get_logger(__name__)


@dataclass
class DeduplicationResult:
    content_hash: str
    is_duplicate: bool
    existing_id: Optional[uuid.UUID] = None


class Deduplicator:
    """Check whether file content has already been ingested for a given tenant."""

    @staticmethod
    def compute_hash(data: bytes) -> str:
        """Return hex SHA-256 of *data*."""
        return hashlib.sha256(data).hexdigest()

    async def check(
        self,
        db: AsyncSession,
        data: bytes,
        tenant_id: uuid.UUID,
    ) -> DeduplicationResult:
        content_hash = self.compute_hash(data)

        stmt = select(RawDocument).where(
            RawDocument.tenant_id == tenant_id,
            RawDocument.content_hash == content_hash,
        )
        result = await db.execute(stmt)
        existing = result.scalar_one_or_none()

        if existing:
            logger.info(
                "Duplicate detected: tenant=%s hash=%s existing_id=%s",
                tenant_id,
                content_hash,
                existing.id,
            )
            return DeduplicationResult(
                content_hash=content_hash,
                is_duplicate=True,
                existing_id=existing.id,
            )

        return DeduplicationResult(content_hash=content_hash, is_duplicate=False)
