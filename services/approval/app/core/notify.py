"""Ask IAM to notify the roles a new review item is assigned to (specs F29-NR-10).

One ``vc.notification.requested`` event per role. The event id is DERIVED from (kind, item,
role), so a retried or redelivered review event yields the same id and IAM stores one
notification (its insert is idempotent on the id). No item text is sent — IAM uses a fixed title.
"""

from __future__ import annotations

import uuid

from shared.events.schemas import NotificationRequestedEvent
from shared.events.topics import KafkaTopic

_NAMESPACE = uuid.UUID("6f1d3c52-8a0b-4c55-9b1e-2f7a0d9e4c31")
_TENANT_ROLES = ("admin", "partner", "analyst", "viewer")


def default_notify(topic, event, key=None) -> None:
    from shared.events.producer import kafka_producer

    kafka_producer.publish(topic, event, key)


def notify_roles(notify, *, tenant_id: str, kind: str, entity_id: str, roles: list[str],
                 dedupe_key: str | None = None) -> int:
    """``dedupe_key`` (default: the entity id) names the occurrence: a redelivered event gives the
    same id, a new occurrence for the same entity (e.g. a memo resubmitted) a new one."""
    sent = 0
    for role in roles:
        if role not in _TENANT_ROLES:
            continue
        event_id = uuid.uuid5(_NAMESPACE, f"{tenant_id}|{kind}|{dedupe_key or entity_id}|{role}")
        notify(KafkaTopic.NOTIFICATION_REQUESTED, NotificationRequestedEvent(
            event_id=event_id, tenant_id=tenant_id, kind=kind, recipient_role=role, entity_id=entity_id), tenant_id)
        sent += 1
    return sent
