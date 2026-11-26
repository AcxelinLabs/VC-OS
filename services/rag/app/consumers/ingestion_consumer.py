import os

from shared.events.consumer import TenantEventConsumer
from shared.events.schemas import IngestionRawEvent
from shared.events.topics import KafkaTopic
from shared.utils.logging import get_logger

logger = get_logger(__name__)

KAFKA_BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092")
CONSUMER_GROUP_ID = "rag-indexer"
POLL_TIMEOUT_MS = 1000

# F27-T04: the columns below exist since the ingestion migration "raw document
# classification and structure" (F27-T01). The previous query selected doc_type and
# sensitivity before they existed, so every event failed with
# `column "doc_type" does not exist`.
_RAW_DOCUMENT_QUERY = (
    "SELECT doc_type, parsed_text, metadata_json, structure_json, sensitivity, previous_version_id "
    "FROM raw_documents "
    "WHERE id = :doc_id AND tenant_id = :tenant_id"
)


async def fetch_raw_document(db, event: IngestionRawEvent):
    """Load the tenant's raw document for an event (None if absent or another tenant's)."""
    from sqlalchemy import text

    result = await db.execute(
        text(_RAW_DOCUMENT_QUERY),
        {"doc_id": str(event.document_id), "tenant_id": event.tenant_id},
    )
    return result.fetchone()


def build_parsed_content(row) -> tuple[str, dict]:
    """Turn a raw_documents row into (doc_type, parsed_content) for RAGService.

    Structure comes from structure_json (F27-T03); metadata_json is still read for
    slides/tables written by older code paths.
    """
    structure = row.structure_json or {}
    legacy = row.metadata_json or {}
    parsed_content: dict = {
        "text": row.parsed_text or "",
        "sensitivity": row.sensitivity or "confidential",
    }
    for key in ("slides", "tables"):
        value = structure.get(key) or legacy.get(key)
        if value:
            parsed_content[key] = value
    return row.doc_type or "document", parsed_content


class IngestionConsumer:
    """Listens for IngestionRawEvent messages and triggers RAG indexing.

    Since F01-T08 the poll loop is the shared ``TenantEventConsumer``: each event is
    handled in a session bound to its ``tenant_id`` (Postgres RLS applies), events
    without a tenant are dead-lettered, offsets are committed per message after success,
    and failures are retried then dead-lettered (previously a failed message was skipped
    without a commit and only retried after a restart).

    ``db_session_factory`` must be a tenant session factory
    (``shared.db.session.make_tenant_sessionmaker``); main.py passes ``TenantSessionLocal``.
    """

    def __init__(self, rag_service, db_session_factory, **consumer_overrides) -> None:
        self._rag_service = rag_service
        options = dict(
            topic=str(KafkaTopic.INGESTION_RAW),
            group_id=CONSUMER_GROUP_ID,
            event_model=IngestionRawEvent,
            handler=self.handle,
            dead_letter_topic=str(KafkaTopic.INGESTION_DEADLETTER),
            session_factory=db_session_factory,
            bootstrap_servers=KAFKA_BOOTSTRAP_SERVERS,
            poll_timeout_ms=POLL_TIMEOUT_MS,
        )
        options.update(consumer_overrides)
        self.consumer = TenantEventConsumer(**options)

    def start(self) -> None:
        """Start the consumer in a background daemon thread."""
        self.consumer.start()
        logger.info("ingestion_consumer_started")

    def stop(self) -> None:
        """Signal the consumer thread to stop and wait for it to finish."""
        self.consumer.stop()
        logger.info("ingestion_consumer_stopped")

    async def handle(self, event: IngestionRawEvent, db) -> None:
        """Load the tenant's raw document and index it. ``db`` is tenant-bound."""
        row = await fetch_raw_document(db, event)
        if row is None:
            logger.warning(
                "ingestion_consumer_document_not_found",
                document_id=str(event.document_id),
                tenant_id=event.tenant_id,
            )
            return

        doc_type, parsed_content = build_parsed_content(row)
        await self._rag_service.index_document(
            document_id=str(event.document_id),
            tenant_id=event.tenant_id,
            doc_type=doc_type,
            source_ref=event.source_ref,
            parsed_content=parsed_content,
            db=db,
        )
        previous = getattr(row, "previous_version_id", None)
        if previous:
            # F30-T14: the new version is indexed (same transaction), so the old one stops being retrieved
            await self._rag_service.supersede_document(document_id=str(previous), tenant_id=event.tenant_id, db=db)
        logger.info(
            "ingestion_consumer_indexed",
            document_id=str(event.document_id),
            tenant_id=event.tenant_id,
        )
