"""CRUD operations for watchlist configuration."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.watchlist import WatchlistConfig


class WatchlistService:

    async def get_config(
        self,
        startup_id: str,
        db: AsyncSession,
        tenant_id: str,
    ) -> WatchlistConfig | None:
        stmt = select(WatchlistConfig).where(
            WatchlistConfig.startup_id == uuid.UUID(startup_id),
            WatchlistConfig.tenant_id == tenant_id,
        )
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def update_config(
        self,
        startup_id: str,
        config_data: dict,
        db: AsyncSession,
        tenant_id: str,
    ) -> WatchlistConfig:
        existing = await self.get_config(startup_id, db, tenant_id)

        if existing:
            for key, value in config_data.items():
                if hasattr(existing, key):
                    setattr(existing, key, value)
            db.add(existing)
            return existing

        config = WatchlistConfig(
            startup_id=uuid.UUID(startup_id),
            tenant_id=tenant_id,
            **config_data,
        )
        db.add(config)
        await db.flush()
        return config

    async def list_active(
        self,
        db: AsyncSession,
        tenant_id: str,
    ) -> list[WatchlistConfig]:
        stmt = select(WatchlistConfig).where(
            WatchlistConfig.tenant_id == tenant_id,
            WatchlistConfig.active.is_(True),
        )
        result = await db.execute(stmt)
        return list(result.scalars().all())
