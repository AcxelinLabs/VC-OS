"""Store usage records from ``vc.llm.usage`` (specs F19-NR-19/20, F29-NR-11/12).

Shared ``TenantEventConsumer``: the session is bound to the event's tenant (RLS applies; events
without a tenant are dead-lettered). Per event:

1. the usage record, in the tenant's session — idempotent (row id = event id, ON CONFLICT DO NOTHING);
2. its content-free mirror for the platform cost report, in a session bound to the PLATFORM tenant
   (same engine as the tenant session, so it stays on the consumer's event loop) — idempotent too,
   and written on every delivery so a retry after a failure completes it;
3. for a NEW record with a cost: the tenant's month-to-date cost against its monthly budget
   (``tenant_budgets``); the first time 80 % / 100 % is reached in a month a ``budget_alerts`` row is
   stored and the tenant admins are notified (soft alert only — owner decision D5).

``vc.tenant.settings_changed`` keeps ``tenant_budgets`` up to date (newer settings versions only).
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.budget import BudgetAlert, PlatformUsageRecord, TenantBudget
from app.models.usage_record import UsageRecord
from shared.auth.platform import platform_tenant_id
from shared.db.session import TenantSessionLocal, make_tenant_sessionmaker, tenant_session
from shared.events.consumer import TenantEventConsumer
from shared.events.schemas import NotificationRequestedEvent, TenantSettingsChangedEvent, UsageRecordedEvent
from shared.events.topics import KafkaTopic
from shared.utils.logging import get_logger

logger = get_logger(__name__)

_FIELDS = ("kind", "purpose", "task_type", "model", "provider", "hosting", "input_tokens", "output_tokens",
           "cache_write_tokens", "cache_read_tokens", "calls", "cost_usd", "decision", "escalated",
           "provisional", "policy_version", "user_sub", "workflow_id")
THRESHOLDS = (80, 100)


def _default_publish(topic, event, key=None) -> None:
    from shared.events.producer import kafka_producer

    kafka_producer.publish(topic, event, key)


def _month_start(moment: datetime) -> datetime:
    return moment.astimezone(timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0)


async def check_budget(db: AsyncSession, tenant_id: str, occurred: datetime, publish) -> list[int]:
    """Store + notify each threshold first reached this month; returns the thresholds alerted now."""
    from shared.observability.metrics import BUDGET_ALERTS_TOTAL

    budget = (await db.execute(select(TenantBudget.monthly_budget_usd)
                               .where(TenantBudget.tenant_id == tenant_id))).scalar_one_or_none()
    if not budget or Decimal(budget) <= 0:
        return []
    start = _month_start(occurred)
    spent = Decimal((await db.execute(select(func.coalesce(func.sum(UsageRecord.cost_usd), 0)).where(
        UsageRecord.tenant_id == tenant_id, UsageRecord.occurred_at >= start))).scalar_one())
    month = start.strftime("%Y-%m")
    alerted = []
    for threshold in THRESHOLDS:
        if spent * 100 < Decimal(budget) * threshold:
            continue
        stored = await db.execute(insert(BudgetAlert).values(
            tenant_id=tenant_id, month=month, threshold=threshold, cost_usd=spent, budget_usd=budget,
        ).on_conflict_do_nothing(constraint="uq_budget_alerts"))
        if stored.rowcount:
            alerted.append(threshold)
            BUDGET_ALERTS_TOTAL.labels(threshold=str(threshold)).inc()
            publish(KafkaTopic.NOTIFICATION_REQUESTED, NotificationRequestedEvent(
                tenant_id=tenant_id, kind="budget_threshold", recipient_role="admin", entity_id=month,
                params={"threshold": threshold, "cost": f"${spent:.2f}", "budget": f"${Decimal(budget):.2f}"}),
                tenant_id)
    return alerted


def make_usage_handler(publish=_default_publish):
    async def handle_usage(event: UsageRecordedEvent, db: AsyncSession) -> None:
        occurred = event.occurred_at
        if occurred.tzinfo is None:                     # BaseEvent default is naive UTC
            occurred = occurred.replace(tzinfo=timezone.utc)
        values = {"id": event.event_id, "tenant_id": event.tenant_id, "occurred_at": occurred,
                  **{f: getattr(event, f) for f in _FIELDS}}
        stored = await db.execute(insert(UsageRecord).values(**values).on_conflict_do_nothing(index_elements=["id"]))

        platform = platform_tenant_id()
        if event.tenant_id != platform:
            async with tenant_session(platform, make_tenant_sessionmaker(db.bind)) as pdb:
                await pdb.execute(insert(PlatformUsageRecord).values(
                    id=event.event_id, tenant_id=platform, subject_tenant_id=event.tenant_id, occurred_at=occurred,
                    kind=event.kind, hosting=event.hosting, model=event.model, calls=event.calls,
                    input_tokens=event.input_tokens, output_tokens=event.output_tokens, cost_usd=event.cost_usd,
                ).on_conflict_do_nothing(index_elements=["id"]))

        # budgets are monthly: a late record from an earlier month raises no alert for that month
        if stored.rowcount and event.cost_usd > 0 and _month_start(occurred) == _month_start(datetime.now(timezone.utc)):
            await check_budget(db, event.tenant_id, occurred, publish)

    return handle_usage


handle_usage = make_usage_handler()


async def handle_settings(event: TenantSettingsChangedEvent, db: AsyncSession) -> None:
    await db.execute(insert(TenantBudget).values(
        tenant_id=event.tenant_id, monthly_budget_usd=event.monthly_budget_usd, settings_version=event.version,
    ).on_conflict_do_update(
        constraint="uq_tenant_budgets_tenant",
        set_={"monthly_budget_usd": event.monthly_budget_usd, "settings_version": event.version,
              "updated_at": text("now()")},
        where=TenantBudget.settings_version < event.version))


def build_usage_consumer(**overrides) -> TenantEventConsumer:
    publish = overrides.pop("notify", _default_publish)
    options = dict(
        topic=str(KafkaTopic.LLM_USAGE),
        group_id="eval-usage-records",
        event_model=UsageRecordedEvent,
        handler=make_usage_handler(publish),
        dead_letter_topic=str(KafkaTopic.LLM_USAGE_DEADLETTER),
        session_factory=TenantSessionLocal,
    )
    options.update(overrides)
    return TenantEventConsumer(**options)


def build_settings_consumer(**overrides) -> TenantEventConsumer:
    options = dict(
        topic=str(KafkaTopic.TENANT_SETTINGS_CHANGED),
        group_id="eval-tenant-budgets",
        event_model=TenantSettingsChangedEvent,
        handler=handle_settings,
        dead_letter_topic=str(KafkaTopic.LLM_USAGE_DEADLETTER),
        session_factory=TenantSessionLocal,
    )
    options.update(overrides)
    return TenantEventConsumer(**options)
