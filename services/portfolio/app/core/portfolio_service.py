"""Orchestrator that ties health scoring, alerts, and persistence together."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.alert_engine import AlertEngine
from app.core.health_scorer import HealthScorer
from app.core.watchlist_service import WatchlistService
from app.models.alert import PortfolioAlert
from app.models.health_score import PortfolioHealthScore


class PortfolioService:

    def __init__(self) -> None:
        self.scorer = HealthScorer()
        self.alert_engine = AlertEngine()
        self.watchlist_service = WatchlistService()

    # ------------------------------------------------------------------ #
    # Health
    # ------------------------------------------------------------------ #

    async def update_health(
        self,
        startup_id: str,
        kpis: dict,
        db: AsyncSession,
        tenant_id: str,
        previous_kpis: dict | None = None,
    ) -> PortfolioHealthScore:
        overall, dimensions = self.scorer.compute_health_score(kpis, previous_kpis)

        score = PortfolioHealthScore(
            startup_id=uuid.UUID(startup_id),
            tenant_id=tenant_id,
            overall_score=overall,
            dimensions_json=dimensions,
            kpis_snapshot_json=kpis,
            scored_at=datetime.now(timezone.utc),
        )
        db.add(score)
        await db.flush()
        return score

    async def get_portfolio_health(
        self,
        db: AsyncSession,
        tenant_id: str,
    ) -> list[PortfolioHealthScore]:
        """Return the latest health score for every startup in the tenant."""
        # Sub-query: latest scored_at per startup
        from sqlalchemy import func

        latest_sub = (
            select(
                PortfolioHealthScore.startup_id,
                func.max(PortfolioHealthScore.scored_at).label("max_scored"),
            )
            .where(PortfolioHealthScore.tenant_id == tenant_id)
            .group_by(PortfolioHealthScore.startup_id)
            .subquery()
        )

        stmt = (
            select(PortfolioHealthScore)
            .join(
                latest_sub,
                (PortfolioHealthScore.startup_id == latest_sub.c.startup_id)
                & (PortfolioHealthScore.scored_at == latest_sub.c.max_scored),
            )
            .where(PortfolioHealthScore.tenant_id == tenant_id)
            .order_by(desc(PortfolioHealthScore.overall_score))
        )
        result = await db.execute(stmt)
        return list(result.scalars().all())

    async def get_startup_health(
        self,
        startup_id: str,
        db: AsyncSession,
        tenant_id: str,
    ) -> PortfolioHealthScore | None:
        stmt = (
            select(PortfolioHealthScore)
            .where(
                PortfolioHealthScore.startup_id == uuid.UUID(startup_id),
                PortfolioHealthScore.tenant_id == tenant_id,
            )
            .order_by(desc(PortfolioHealthScore.scored_at))
            .limit(1)
        )
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    # ------------------------------------------------------------------ #
    # Alerts
    # ------------------------------------------------------------------ #

    async def check_alerts(
        self,
        startup_id: str,
        kpis: dict,
        previous_kpis: dict | None,
        db: AsyncSession,
        tenant_id: str,
    ) -> list[PortfolioAlert]:
        """Evaluate KPIs, persist any triggered alerts, return them."""
        # Load custom thresholds if watchlist is configured
        wl_config = await self.watchlist_service.get_config(startup_id, db, tenant_id)
        thresholds = wl_config.alert_thresholds_json if wl_config else None

        raw_alerts = self.alert_engine.evaluate_alerts(kpis, previous_kpis, thresholds)

        persisted: list[PortfolioAlert] = []
        for a in raw_alerts:
            alert = PortfolioAlert(
                startup_id=uuid.UUID(startup_id),
                tenant_id=tenant_id,
                alert_type=a["alert_type"],
                severity=a["severity"],
                title=a["title"],
                description=a["description"],
                metric_name=a.get("metric_name"),
                threshold_value=a.get("threshold_value"),
                actual_value=a.get("actual_value"),
            )
            db.add(alert)
            persisted.append(alert)

        if persisted:
            await db.flush()

        return persisted

    async def get_active_alerts(
        self,
        db: AsyncSession,
        tenant_id: str,
        startup_id: str | None = None,
    ) -> list[PortfolioAlert]:
        stmt = select(PortfolioAlert).where(
            PortfolioAlert.tenant_id == tenant_id,
            PortfolioAlert.acknowledged.is_(False),
        )
        if startup_id:
            stmt = stmt.where(
                PortfolioAlert.startup_id == uuid.UUID(startup_id),
            )
        stmt = stmt.order_by(desc(PortfolioAlert.created_at)).limit(100)
        result = await db.execute(stmt)
        return list(result.scalars().all())

    async def acknowledge_alert(
        self,
        alert_id: str,
        acknowledged_by: str,
        db: AsyncSession,
        tenant_id: str,
    ) -> PortfolioAlert | None:
        stmt = select(PortfolioAlert).where(
            PortfolioAlert.id == uuid.UUID(alert_id),
            PortfolioAlert.tenant_id == tenant_id,
        )
        result = await db.execute(stmt)
        alert = result.scalar_one_or_none()
        if alert:
            alert.acknowledged = True
            alert.acknowledged_by = acknowledged_by
            alert.acknowledged_at = datetime.now(timezone.utc)
            db.add(alert)
        return alert
