import asyncio
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from shared.auth.middleware import CurrentUser, deny_startup_sandbox, get_current_user
from shared.db.session import get_tenant_db
from shared.events.schemas import ApprovalDecidedEvent
from shared.events.topics import KafkaTopic
from shared.utils.logging import get_logger

from app.core.annotation_service import AnnotationService
from app.core.approval_gateway import ApprovalGateway
from app.core.decision_history import DecisionHistory
from app.core.notification_service import NotificationService
from app.core.review_queue import ReviewQueue
from app.schemas.annotation import AnnotationCreate, AnnotationRead
from app.schemas.decision import DecisionCreate, DecisionRead
from app.schemas.review_item import ReviewItemCreate, ReviewItemRead

# VC-firm-only service: startup-sandbox tenants get 403 on every route (F01-T12, NR-11).
router = APIRouter(dependencies=[Depends(deny_startup_sandbox)])

review_queue = ReviewQueue()
approval_gateway = ApprovalGateway()
annotation_service = AnnotationService()
notification_service = NotificationService()
decision_history = DecisionHistory()
logger = get_logger(__name__)

# Review items only the platform may create (they authorise follow-up actions such as
# releasing a quarantined document or approving a memo); a user-created item of these types is
# refused. publish_memo added 2026-11-22 (F07-NR-09): memo items come only from a memo submission.
SYSTEM_ONLY_ACTIONS = frozenset({"document_quarantine", "guard_review", "publish_memo"})


def _publisher():
    from shared.events.producer import kafka_producer

    return kafka_producer.publish


async def _publish_decision(item, decision, publish=None) -> None:
    """Tell the owning service about a decision (F02-T05). Published BEFORE the request's
    transaction commits: if publishing fails the request fails and the decision is rolled back,
    so a retry is possible and no decision exists that its service never heard about."""
    version = (item.context_json or {}).get("version")
    event = ApprovalDecidedEvent(
        tenant_id=item.tenant_id, review_item_id=item.id, entity_type=item.entity_type, entity_id=item.entity_id,
        action_type=item.action_type, decision=decision.decision, decided_by=decision.decided_by,
        entity_version=version if isinstance(version, int) else None,
        comment=(decision.comment or None) and decision.comment[:2000],
    )
    try:
        await asyncio.to_thread(publish or _publisher(), KafkaTopic.APPROVAL_DECIDED, event, str(item.entity_id))
    except Exception as exc:  # noqa: BLE001
        logger.error("approval_decision_publish_failed", item_id=str(item.id), error_type=type(exc).__name__)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                            "The decision could not be delivered to the owning service; nothing was saved. "
                            "Please retry.") from None


async def _commit_before_response(db: AsyncSession) -> None:
    """Commit BEFORE the response is sent (found 2026-11-26). The session dependency commits in its teardown,
    which FastAPI runs after the response has been sent; the reviewer's page re-reads the queue as soon as the
    decision returns, could read the not-yet-committed state and keep showing a decided item as pending."""
    await db.commit()


# ---------------------------------------------------------------------------
# Queue endpoints
# ---------------------------------------------------------------------------

@router.get("/v1/queue", response_model=list[ReviewItemRead])
async def list_queue(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
    status_filter: str = Query("pending", alias="status"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    """Return the reviewer's pending items filtered by their roles."""
    items = await review_queue.get_queue(
        db=db,
        tenant_id=user.tenant_id,
        roles=user.roles,
        status=status_filter,
        page=page,
        page_size=page_size,
    )
    return items


@router.get("/v1/queue/{item_id}", response_model=ReviewItemRead)
async def get_queue_item(
    item_id: UUID,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
):
    item = await review_queue.get_item(item_id, db, user.tenant_id)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Review item not found")
    return item


@router.post("/v1/queue", response_model=ReviewItemRead, status_code=status.HTTP_201_CREATED)
async def create_queue_item(
    body: ReviewItemCreate,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
):
    """Create a new review item (usually system-triggered)."""
    if body.action_type in SYSTEM_ONLY_ACTIONS:
        raise HTTPException(status.HTTP_403_FORBIDDEN, f"'{body.action_type}' review items are created by VC-OS only")
    item = await review_queue.create_item(data=body, db=db, tenant_id=user.tenant_id)
    await notification_service.notify_reviewers(item, user.tenant_id)
    return item


# ---------------------------------------------------------------------------
# Decision endpoints
# ---------------------------------------------------------------------------

@router.post("/v1/queue/{item_id}/approve", response_model=DecisionRead)
async def approve_item(
    item_id: UUID,
    body: DecisionCreate,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
):
    decision = await approval_gateway.approve(
        item_id=item_id,
        user_id=user.sub,
        user_roles=user.roles,
        comment=body.comment,
        db=db,
        tenant_id=user.tenant_id,
    )
    item = await review_queue.get_item(item_id, db, user.tenant_id)
    if item:
        await _publish_decision(item, decision)
        await notification_service.notify_requester(item, decision)
    await _commit_before_response(db)
    return decision


@router.post("/v1/queue/{item_id}/reject", response_model=DecisionRead)
async def reject_item(
    item_id: UUID,
    body: DecisionCreate,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
):
    decision = await approval_gateway.reject(
        item_id=item_id,
        user_id=user.sub,
        user_roles=user.roles,
        comment=body.comment,
        db=db,
        tenant_id=user.tenant_id,
    )
    item = await review_queue.get_item(item_id, db, user.tenant_id)
    if item:
        await _publish_decision(item, decision)
        await notification_service.notify_requester(item, decision)
    await _commit_before_response(db)
    return decision


@router.post("/v1/queue/{item_id}/revise", response_model=DecisionRead)
async def revise_item(
    item_id: UUID,
    body: DecisionCreate,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
):
    decision = await approval_gateway.request_revision(
        item_id=item_id,
        user_id=user.sub,
        user_roles=user.roles,
        comment=body.comment,
        db=db,
        tenant_id=user.tenant_id,
    )
    item = await review_queue.get_item(item_id, db, user.tenant_id)
    if item:
        await _publish_decision(item, decision)
        await notification_service.notify_requester(item, decision)
    await _commit_before_response(db)
    return decision


# ---------------------------------------------------------------------------
# Annotation endpoints
# ---------------------------------------------------------------------------

@router.post(
    "/v1/queue/{item_id}/annotations",
    response_model=AnnotationRead,
    status_code=status.HTTP_201_CREATED,
)
async def add_annotation(
    item_id: UUID,
    body: AnnotationCreate,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
):
    # Verify the review item exists
    item = await review_queue.get_item(item_id, db, user.tenant_id)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Review item not found")

    annotation = await annotation_service.add_annotation(
        review_item_id=item_id,
        author_id=user.sub,
        content=body.content,
        annotation_type=body.annotation_type,
        db=db,
        tenant_id=user.tenant_id,
    )
    return annotation


@router.get("/v1/queue/{item_id}/annotations", response_model=list[AnnotationRead])
async def list_annotations(
    item_id: UUID,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
):
    annotations = await annotation_service.get_annotations(
        review_item_id=item_id,
        db=db,
        tenant_id=user.tenant_id,
    )
    return annotations


# ---------------------------------------------------------------------------
# Decision history endpoints
# ---------------------------------------------------------------------------

@router.get("/v1/decisions/{entity_id}", response_model=list[DecisionRead])
async def get_entity_decisions(
    entity_id: UUID,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
):
    decisions = await decision_history.get_decisions_for_entity(
        entity_id=entity_id,
        db=db,
        tenant_id=user.tenant_id,
    )
    return decisions
