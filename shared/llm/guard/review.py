"""Route guard-flagged AI results to human review (specs F02-NR-03).

Services persist ``review_required`` + reason codes on their result and call
:func:`request_review`; the approval service consumes the event and creates a pending
review item (``services/approval/app/consumers/guard_review_consumer.py``).
"""

from __future__ import annotations

import asyncio
import uuid

from shared.events.schemas import GuardReviewRequestedEvent
from shared.events.topics import KafkaTopic
from shared.utils.logging import get_logger

logger = get_logger(__name__)


async def request_review(bound, *, entity_type: str, entity_id: uuid.UUID, publish=None) -> bool:
    """Publish a review request if ``bound`` (a BoundGuard) collected a review flag.

    Returns whether a request was published. A publish failure is logged and re-raised —
    the caller decides (results are persisted with ``review_required`` regardless).
    """
    if not bound.review_required:
        return False
    if publish is None:
        from shared.events.producer import kafka_producer

        publish = kafka_producer.publish
    event = GuardReviewRequestedEvent(
        tenant_id=bound.tenant_id, entity_type=entity_type, entity_id=entity_id,
        purpose=bound.ctx.purpose, codes=bound.codes(), requested_by=bound.ctx.user_sub,
    )
    await asyncio.to_thread(publish, KafkaTopic.GUARD_REVIEW_REQUESTED, event, str(entity_id))
    logger.info("guard_review_requested", entity_type=entity_type, entity_id=str(entity_id),
                codes=",".join(bound.codes()))
    return True
