"""Screening service — orchestrates the full startup scoring pipeline."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.events.producer import kafka_producer
from shared.events.schemas import StartupScoredEvent
from shared.events.topics import KafkaTopic
from shared.llm.guard import BoundGuard
from shared.llm.guard.review import request_review
from shared.utils.logging import get_logger

from app.core.explanation_service import ExplanationService
from app.core.scorecard_engine import DEFAULT_SCORECARD, ScorecardEngine
from app.core.signal_extractor import SignalExtractor
from app.models.score_result import ScoreResult
from app.models.scorecard_template import ScorecardTemplate
from app.models.startup import Startup

logger = get_logger(__name__)


class ScreeningService:
    """Orchestrates signal extraction, scoring, explanation, and persistence."""

    def __init__(self) -> None:
        self._signal_extractor = SignalExtractor()
        self._scorecard_engine = ScorecardEngine()
        self._explanation_service = ExplanationService()

    async def score_startup(
        self,
        startup_id: str,
        tenant_id: str,
        auth_token: str,
        db: AsyncSession,
        llm: BoundGuard,
    ) -> ScoreResult:
        """
        Run the full scoring pipeline for a startup.

        Steps:
            1. Load Startup from DB.
            2. Load default ScorecardTemplate (or fall back to DEFAULT_SCORECARD).
            3. Extract signals via SignalExtractor (calls RAG service over HTTP).
            4. Score each dimension via ScorecardEngine.
            5. Compute composite score.
            6. Generate explanation via ExplanationService.
            7. Save ScoreResult to DB.
            8. Publish StartupScoredEvent to Kafka.
            9. Return ScoreResult.

        Args:
            startup_id: UUID string of the startup to score.
            tenant_id: Tenant scope for row-level isolation.
            auth_token: Bearer token for downstream service calls.
            db: Async database session.
            llm: guard bound to the caller's tenant (F02); all model calls go through it.

        Returns:
            The persisted ScoreResult (``review_required`` + ``guard_flags_json`` set when the
            guard flagged anything; a review request is then published).

        Raises:
            ValueError: If the startup is not found.
            GuardOutputInvalid / GuardBlocked / provider errors: nothing is persisted (F02-R-04).
        """
        # 1. Load Startup from DB
        startup_uuid = uuid.UUID(startup_id)
        stmt = select(Startup).where(
            Startup.id == startup_uuid,
            Startup.tenant_id == tenant_id,
        )
        result = await db.execute(stmt)
        startup = result.scalar_one_or_none()
        if startup is None:
            raise ValueError(f"Startup {startup_id} not found for tenant {tenant_id}")

        # 2. Load default ScorecardTemplate
        template_stmt = select(ScorecardTemplate).where(
            ScorecardTemplate.tenant_id == tenant_id,
            ScorecardTemplate.is_default == True,  # noqa: E712
        )
        template_result = await db.execute(template_stmt)
        scorecard_template = template_result.scalar_one_or_none()

        if scorecard_template is None:
            # No tenant template yet: persist the built-in default as the tenant's default
            # template (2026-11-15 fix: the old code used a made-up scorecard_id that was not in
            # scorecard_templates, so every score insert violated the foreign key and scoring
            # never worked for a tenant without a template). Deterministic id per tenant.
            scorecard_template = ScorecardTemplate(
                id=uuid.uuid5(uuid.NAMESPACE_DNS, f"default-scorecard-{tenant_id}"),
                tenant_id=tenant_id,
                name="VC-OS default scorecard",
                is_default=True,
                dimensions_json=[
                    {"name": name, "weight": cfg["weight"], "max_score": cfg["max_score"]}
                    for name, cfg in DEFAULT_SCORECARD.items()
                ],
            )
            db.add(scorecard_template)
            await db.flush()
        template_dict = self._scorecard_engine.build_template_dict(scorecard_template.dimensions_json or [])
        scorecard_id = scorecard_template.id

        dimensions = list(template_dict.keys())

        # 3. Extract signals via SignalExtractor
        signals = await self._signal_extractor.extract_signals(
            startup_id=startup_id,
            tenant_id=tenant_id,
            auth_token=auth_token,
            dimensions=dimensions,
        )

        # 4. Score each dimension via ScorecardEngine
        dimension_scores: dict[str, float] = {}
        for dim in dimensions:
            dim_signals = signals.get(dim, [])
            max_score = template_dict[dim].get("max_score", 10.0)
            score = self._scorecard_engine.score_dimension(
                dimension=dim,
                signals=dim_signals,
                llm=llm,
                max_score=max_score,
            )
            dimension_scores[dim] = score

        # 5. Compute composite score
        composite_score = self._scorecard_engine.compute_composite(
            dimension_scores=dimension_scores,
            template=template_dict,
        )

        # 6. Generate explanation via ExplanationService
        strengths, weaknesses, recommendation, explanation = (
            self._explanation_service.generate_explanation(
                startup_name=startup.name,
                dimension_scores=dimension_scores,
                composite_score=composite_score,
                signals=signals,
                llm=llm,
            )
        )

        # 7. Save ScoreResult to DB
        score_result = ScoreResult(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            startup_id=startup_uuid,
            scorecard_id=scorecard_id,
            composite_score=composite_score,
            dimension_scores_json=dimension_scores,
            strengths_json=strengths,
            weaknesses_json=weaknesses,
            recommendation=recommendation,
            explanation=explanation,
            scored_at=datetime.now(timezone.utc),
            review_required=llm.review_required,
            guard_flags_json=llm.codes(),
        )
        db.add(score_result)
        await db.flush()

        # 7b. Guard-flagged result → human review (F02-NR-03). The flag is persisted above, so
        # a publish failure does not lose it; it is logged and the review can be re-requested.
        try:
            await request_review(llm, entity_type="startup_score", entity_id=score_result.id)
        except Exception as exc:  # noqa: BLE001
            logger.error("guard_review_publish_failed", error_type=type(exc).__name__)

        # 8. Publish StartupScoredEvent to Kafka
        try:
            event = StartupScoredEvent(
                tenant_id=tenant_id,
                startup_id=startup_uuid,
                composite_score=composite_score,
                scorecard_id=scorecard_id,
                dimension_scores=dimension_scores,
            )
            kafka_producer.publish(
                topic=KafkaTopic.STARTUP_SCORED,
                event=event,
                key=str(startup_uuid),
            )
        except Exception as exc:
            logger.warning(
                "Failed to publish StartupScoredEvent for startup_id=%s: %s",
                startup_id,
                exc,
            )

        # 9. Return ScoreResult
        logger.info(
            "Scored startup=%s composite=%.1f recommendation=%s",
            startup_id,
            composite_score,
            recommendation,
        )
        return score_result
