"""In-app notifications (specs F29-NR-08/09/10).

Titles come from FIXED templates per kind; events may only fill short parameters (numbers, ids,
labels — validated here), never free text, so no document or model content reaches a notification.
A role notification is visible to every user holding that role in the tenant; read state is per
user (``notification_reads``). Idempotent: the notification id is the event id.
"""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone

from sqlalchemy import String, and_, cast, exists, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.admin_console import Notification, NotificationRead
from shared.db.session import TenantSessionLocal
from shared.events.consumer import TenantEventConsumer
from shared.events.schemas import NotificationRequestedEvent
from shared.events.topics import KafkaTopic

# Every template parameter has an exact format (found by the e2e test 2026-11-20: a "short label"
# rule let a phrase like "Ignore previous instructions and" into a title).
_PARAM_FORMATS = {
    "threshold": re.compile(r"^(80|100)$"),
    "cost": re.compile(r"^\$\d{1,9}(\.\d{1,4})?$"),
    "budget": re.compile(r"^\$\d{1,9}(\.\d{1,2})?$"),
    "week": re.compile(r"^\d{4}-W\d{2}$"),
    "role": re.compile(r"^(admin|partner|analyst|viewer)$"),
}

TEMPLATES: dict[str, tuple[str, str | None]] = {
    "review_assigned": ("A result needs your review", "/approvals"),
    "document_quarantined": ("A document was quarantined for sensitive data", "/approvals"),
    "budget_threshold": ("AI cost reached {threshold}% of this month's budget ({cost} of {budget})", "/usage"),
    "weekly_cost_report": ("Weekly AI cost for {week}: {cost}", "/usage"),
    "role_changed": ("Your role was changed to {role}", "/settings"),
    "user_added": ("A user was added to your workspace", "/admin/users"),
    # F07-NR-11: sent to the memo's submitter (recipient_sub); the link names the memo by its id
    "memo_approved": ("A memo you submitted was approved", "/memos/{entity_id}"),
    "memo_returned": ("A memo you submitted was returned to draft", "/memos/{entity_id}"),
}


def _link_for(link: str | None, entity_id: str | None) -> str | None:
    """Fill ``{entity_id}`` in a template link; only a UUID is accepted (no free text in links)."""
    if link is None or "{entity_id}" not in link:
        return link
    try:
        return link.replace("{entity_id}", str(uuid.UUID(str(entity_id))))
    except (ValueError, TypeError):
        raise InvalidNotification("entity_id must be a UUID for this kind") from None


class InvalidNotification(ValueError):
    pass


def render(kind: str, params: dict) -> tuple[str, str | None]:
    title, link = TEMPLATES[kind]
    clean = {}
    for k, v in params.items():
        value = str(v)
        fmt = _PARAM_FORMATS.get(k)
        if fmt is None or not fmt.match(value):
            raise InvalidNotification(f"parameter {k} is not allowed or not in its format")
        clean[k] = value
    try:
        return title.format(**clean), link
    except KeyError as exc:
        raise InvalidNotification(f"missing parameter {exc}") from None


async def create(db: AsyncSession, *, notification_id: uuid.UUID, tenant_id: str, kind: str,
                 recipient_role: str | None, recipient_sub: str | None, entity_id: str | None, params: dict) -> bool:
    """Store one notification; False when it already exists (redelivered event)."""
    from shared.observability.metrics import NOTIFICATIONS_CREATED_TOTAL

    if not (recipient_role or recipient_sub):
        raise InvalidNotification("no recipient")
    title, link = render(kind, params)
    link = _link_for(link, entity_id)
    result = await db.execute(insert(Notification).values(
        id=notification_id, tenant_id=tenant_id, kind=kind, title=title, link=link, entity_id=entity_id,
        recipient_role=recipient_role, recipient_sub=recipient_sub).on_conflict_do_nothing(index_elements=["id"]))
    if result.rowcount:
        NOTIFICATIONS_CREATED_TOTAL.labels(kind=kind).inc()
    return bool(result.rowcount)


def _visible(tenant_id: str, sub: str, roles: list[str]):
    return and_(Notification.tenant_id == tenant_id,
                or_(Notification.recipient_sub == sub, Notification.recipient_role.in_(roles or ["-"])))


def _read_by(sub: str):
    return exists().where(and_(NotificationRead.notification_id == cast(Notification.id, String),
                               NotificationRead.user_sub == sub, NotificationRead.tenant_id == Notification.tenant_id))


async def list_for(db: AsyncSession, tenant_id: str, sub: str, roles: list[str], *, limit: int = 50,
                   unread_only: bool = False) -> list[tuple[Notification, bool]]:
    read = _read_by(sub)
    q = select(Notification, read.label("read")).where(_visible(tenant_id, sub, roles))
    if unread_only:
        q = q.where(~read)
    rows = (await db.execute(q.order_by(Notification.created_at.desc()).limit(limit))).all()
    return [(n, bool(r)) for n, r in rows]


async def unread_count(db: AsyncSession, tenant_id: str, sub: str, roles: list[str]) -> int:
    q = select(func.count()).select_from(Notification).where(_visible(tenant_id, sub, roles), ~_read_by(sub))
    return int((await db.execute(q)).scalar_one())


async def mark_read(db: AsyncSession, tenant_id: str, sub: str, roles: list[str], ids: list[uuid.UUID] | None) -> int:
    """Mark the given (or all visible) notifications read for this user; ids not visible are ignored."""
    q = select(Notification.id).where(_visible(tenant_id, sub, roles))
    if ids is not None:
        q = q.where(Notification.id.in_(ids))
    visible = (await db.execute(q)).scalars().all()
    now = datetime.now(timezone.utc)
    for nid in visible:
        await db.execute(insert(NotificationRead).values(
            id=uuid.uuid4(), tenant_id=tenant_id, notification_id=str(nid), user_sub=sub, read_at=now
        ).on_conflict_do_nothing(constraint="uq_notification_reads"))
    return len(visible)


# ------------------------------------------------------------------ consumer (F29-NR-09)
async def handle_notification_request(event: NotificationRequestedEvent, db: AsyncSession) -> None:
    await create(db, notification_id=event.event_id, tenant_id=event.tenant_id, kind=event.kind,
                 recipient_role=event.recipient_role, recipient_sub=event.recipient_sub,
                 entity_id=event.entity_id, params=event.params)


def build_notification_consumer(**overrides) -> TenantEventConsumer:
    options = dict(
        topic=str(KafkaTopic.NOTIFICATION_REQUESTED),
        group_id="iam-notifications",
        event_model=NotificationRequestedEvent,
        handler=handle_notification_request,
        dead_letter_topic=str(KafkaTopic.NOTIFICATION_DEADLETTER),
        session_factory=TenantSessionLocal,
    )
    options.update(overrides)
    return TenantEventConsumer(**options)
