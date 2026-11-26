from shared.utils.logging import get_logger

from app.models.decision import Decision
from app.models.review_item import ReviewItem

logger = get_logger(__name__)


class NotificationService:
    """Placeholder notification service.

    Real implementation would dispatch via email, Slack, or a message bus.
    """

    async def notify_reviewers(self, review_item: ReviewItem, tenant_id: str) -> None:
        roles = review_item.assigned_roles or []
        logger.info(
            "Notification: new review item '%s' (id=%s) for roles %s in tenant %s",
            review_item.title,
            review_item.id,
            roles,
            tenant_id,
        )

    async def notify_requester(self, review_item: ReviewItem, decision: Decision) -> None:
        logger.info(
            "Notification: review item '%s' (id=%s) decided as '%s' by %s",
            review_item.title,
            review_item.id,
            decision.decision,
            decision.decided_by,
        )
