"""Document retention (specs F29-NR-16).

1. ``handle_settings`` keeps ``retention_schedules`` (rows owned by the platform tenant) from
   ``vc.tenant.settings_changed`` — only newer settings versions win.
2. ``RetentionJob.run_once`` reads the schedule in a platform session, then for each tenant with a
   retention period selects, in THAT tenant's session (RLS), the documents ingested before the
   cutoff (batches). Per document: delete the stored file, publish ``vc.document.deleted`` (rag and
   entity delete what they derived), delete the row and commit. If the publish fails the row is
   rolled back, so the next run retries; every step is idempotent.
3. ``run_forever`` repeats every ``RETENTION_INTERVAL_SECONDS`` (default 3600).

Never deleted here (F30-NR-20/22, owner decisions D7/D8 2026-11-22): fund policy documents
(``UNDELETABLE_DOC_TYPES``) and any startup tenant's documents. Only whole-tenant erasure removes them.

Logs and metrics carry counts and codes only — no file names, keys or text.
"""

from __future__ import annotations

import asyncio
import os
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.raw_document import RawDocument
from app.models.retention_schedule import RetentionSchedule
from shared.auth.jwt_policy import TenantClass, tenant_class_of
from shared.auth.platform import platform_tenant_id
from shared.documents.types import UNDELETABLE_DOC_TYPES
from shared.db.session import TenantSessionLocal, tenant_session
from shared.events.consumer import TenantEventConsumer
from shared.events.schemas import DocumentDeletedEvent, TenantSettingsChangedEvent
from shared.events.topics import KafkaTopic
from shared.utils.logging import get_logger

logger = get_logger(__name__)
BATCH = 200


# ------------------------------------------------------------------ schedule from settings events
def make_settings_handler(sessions: async_sessionmaker | None = None):
    async def handle_settings(event: TenantSettingsChangedEvent, db: AsyncSession) -> None:
        platform = platform_tenant_id()
        if event.tenant_id == platform:
            return
        factory = sessions
        if factory is None:
            from shared.db.session import make_tenant_sessionmaker

            factory = make_tenant_sessionmaker(db.bind)      # same engine → same event loop as the consumer
        async with tenant_session(platform, factory) as pdb:
            await pdb.execute(insert(RetentionSchedule).values(
                tenant_id=platform, subject_tenant_id=event.tenant_id, retention_days=event.retention_days,
                settings_version=event.version,
            ).on_conflict_do_update(
                constraint="uq_retention_schedules_subject",
                set_={"retention_days": event.retention_days, "settings_version": event.version,
                      "updated_at": text("now()")},
                where=RetentionSchedule.settings_version < event.version))

    return handle_settings


def build_settings_consumer(**overrides) -> TenantEventConsumer:
    sessions = overrides.pop("platform_sessions", None)
    options = dict(
        topic=str(KafkaTopic.TENANT_SETTINGS_CHANGED),
        group_id="ingestion-retention-schedules",
        event_model=TenantSettingsChangedEvent,
        handler=make_settings_handler(sessions),
        dead_letter_topic=str(KafkaTopic.DOCUMENT_DEADLETTER),
        session_factory=TenantSessionLocal,
    )
    options.update(overrides)
    return TenantEventConsumer(**options)


# ------------------------------------------------------------------ the job
def _default_publish(topic, event, key=None) -> None:
    from shared.events.producer import kafka_producer

    kafka_producer.publish(topic, event, key)


@dataclass
class RunReport:
    tenants: int = 0
    deleted: int = 0
    failed_tenants: list[str] = field(default_factory=list)


class RetentionJob:
    def __init__(self, *, sessions: async_sessionmaker | None = None, storage=None, publish=_default_publish) -> None:
        self.sessions = sessions or TenantSessionLocal
        self._storage = storage
        self.publish = publish

    @property
    def storage(self):
        if self._storage is None:
            from app.core.s3_client import S3Client

            self._storage = S3Client()
        return self._storage

    async def schedules(self) -> list[tuple[str, int]]:
        async with tenant_session(platform_tenant_id(), self.sessions) as db:
            rows = (await db.execute(select(RetentionSchedule.subject_tenant_id, RetentionSchedule.retention_days)
                                     .where(RetentionSchedule.tenant_id == platform_tenant_id(),
                                            RetentionSchedule.retention_days.is_not(None)))).all()
        # F30-NR-22 / D7: startup tenants never lose documents to retention (their evaluated
        # materials are add-only), even if a schedule exists from before 2026-11-22.
        return [(r.subject_tenant_id, int(r.retention_days)) for r in rows
                if tenant_class_of(r.subject_tenant_id) != TenantClass.STARTUP]

    async def expire_tenant(self, tenant_id: str, retention_days: int, now: datetime) -> int:
        from shared.observability.metrics import RETENTION_DOCUMENTS_DELETED_TOTAL

        cutoff = now - timedelta(days=retention_days)
        deleted = 0
        while True:
            async with tenant_session(tenant_id, self.sessions) as db:
                ids = (await db.execute(select(RawDocument.id).where(
                    RawDocument.tenant_id == tenant_id, RawDocument.created_at < cutoff,
                    RawDocument.doc_type.not_in(UNDELETABLE_DOC_TYPES))       # policies: never (F30-NR-20)
                    .order_by(RawDocument.created_at).limit(BATCH))).scalars().all()
            if not ids:
                return deleted
            for doc_id in ids:
                # one transaction per document: file, event, row — a failed publish rolls the row back
                async with tenant_session(tenant_id, self.sessions) as db:
                    doc = (await db.execute(select(RawDocument).where(
                        RawDocument.id == doc_id, RawDocument.tenant_id == tenant_id))).scalar_one_or_none()
                    if doc is None or doc.doc_type in UNDELETABLE_DOC_TYPES:
                        continue
                    if doc.s3_key:
                        await asyncio.to_thread(self.storage.delete_object, doc.s3_key, tenant_id)
                    self.publish(KafkaTopic.DOCUMENT_DELETED,
                                 DocumentDeletedEvent(tenant_id=tenant_id, document_id=doc_id), tenant_id)
                    await db.delete(doc)
                deleted += 1
                RETENTION_DOCUMENTS_DELETED_TOTAL.inc()

    async def run_once(self, now: datetime | None = None) -> RunReport:
        from shared.observability.metrics import RETENTION_RUNS_TOTAL

        now = now or datetime.now(timezone.utc)
        report = RunReport()
        for tenant_id, days in await self.schedules():
            report.tenants += 1
            try:
                report.deleted += await self.expire_tenant(tenant_id, days, now)
                RETENTION_RUNS_TOTAL.labels(outcome="ok").inc()
            except Exception as exc:  # noqa: BLE001 — one tenant's failure must not stop the others
                RETENTION_RUNS_TOTAL.labels(outcome="error").inc()
                report.failed_tenants.append(tenant_id)
                logger.error("retention_tenant_failed", error_type=type(exc).__name__)
        logger.info("retention_run", tenants=report.tenants, deleted=report.deleted,
                    failed=len(report.failed_tenants))
        return report


async def run_forever(job: RetentionJob, stop: asyncio.Event) -> None:
    interval = float(os.getenv("RETENTION_INTERVAL_SECONDS", "3600"))
    while not stop.is_set():
        try:
            await job.run_once()
        except Exception as exc:  # noqa: BLE001 — schedule read failure: counted, retried next interval
            from shared.observability.metrics import RETENTION_RUNS_TOTAL

            RETENTION_RUNS_TOTAL.labels(outcome="error").inc()
            logger.error("retention_run_failed", error_type=type(exc).__name__)
        try:
            await asyncio.wait_for(stop.wait(), timeout=interval)
        except asyncio.TimeoutError:
            pass
