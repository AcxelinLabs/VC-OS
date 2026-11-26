"""Ranking service — sorts startups by their latest composite score."""
from __future__ import annotations

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.score_result import ScoreResult
from app.models.startup import Startup
from app.schemas.screening import RankedStartup, ScoreResultRead, StartupRead
from shared.utils.logging import get_logger

logger = get_logger(__name__)


class RankingService:
    """Fetches and sorts startups by composite score for the pipeline view."""

    async def get_ranked_pipeline(
        self,
        db: AsyncSession,
        tenant_id: str,
        page: int = 1,
        page_size: int = 20,
        sector: str | None = None,
        stage: str | None = None,
    ) -> list[RankedStartup]:
        """
        Return startups ranked by their most recent composite_score (descending).

        Startups without any score result appear at the bottom with score 0.0.

        Args:
            db: Async database session.
            tenant_id: Tenant scope for row-level isolation.
            page: 1-based page number.
            page_size: Number of results per page.
            sector: Optional sector filter.
            stage: Optional stage filter.

        Returns:
            List of RankedStartup objects sorted highest score first.
        """
        # Fetch all startups for this tenant (with optional filters)
        stmt = select(Startup).where(Startup.tenant_id == tenant_id)
        if sector:
            stmt = stmt.where(Startup.sector == sector)
        if stage:
            stmt = stmt.where(Startup.stage == stage)

        offset = (page - 1) * page_size
        stmt = stmt.offset(offset).limit(page_size)
        result = await db.execute(stmt)
        startups = result.scalars().all()

        if not startups:
            return []

        startup_ids = [s.id for s in startups]

        # Fetch the latest ScoreResult for each startup (max scored_at per startup)
        # We use a subquery to get the most recent score per startup.
        latest_scores: dict[str, ScoreResult] = {}
        for sid in startup_ids:
            score_stmt = (
                select(ScoreResult)
                .where(
                    ScoreResult.startup_id == sid,
                    ScoreResult.tenant_id == tenant_id,
                )
                .order_by(desc(ScoreResult.scored_at))
                .limit(1)
            )
            score_result = await db.execute(score_stmt)
            sr = score_result.scalar_one_or_none()
            if sr is not None:
                latest_scores[str(sid)] = sr

        # Build and sort ranked list
        ranked: list[RankedStartup] = []
        for startup in startups:
            latest_score = latest_scores.get(str(startup.id))
            composite = latest_score.composite_score if latest_score else 0.0
            recommendation = latest_score.recommendation if latest_score else "watch"

            ranked.append(
                RankedStartup(
                    startup=StartupRead.model_validate(startup),
                    latest_score=(
                        ScoreResultRead.model_validate(latest_score)
                        if latest_score
                        else None
                    ),
                    composite_score=composite,
                    recommendation=recommendation,
                )
            )

        ranked.sort(key=lambda r: r.composite_score, reverse=True)
        return ranked
