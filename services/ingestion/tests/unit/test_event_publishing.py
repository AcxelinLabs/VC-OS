"""SYS-T14 / F01-T08: ingestion event publishing.

- the document is committed BEFORE the event is published (consumers load it by id);
- publish() is synchronous and is not awaited directly (it used to raise TypeError);
- a publish failure is recorded on the job as ``publish_failed``;
- a failed ingestion dead-letters a valid DeadLetterEvent (it used to build an
  IngestionRawEvent with document_id="" which never validated).
"""

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.core.ingestion_service import IngestionService
from shared.events.schemas import DeadLetterEvent, IngestionRawEvent
from shared.events.topics import KafkaTopic


def _service(order: list, download=b"hello world"):
    db = AsyncMock()

    def _add(obj):
        if getattr(obj, "id", None) is None:
            obj.id = uuid.uuid4()

    db.add = MagicMock(side_effect=_add)
    db.commit = AsyncMock(side_effect=lambda: order.append("commit"))
    s3 = MagicMock()
    if isinstance(download, Exception):
        s3.download_bytes.side_effect = download
    else:
        s3.download_bytes.return_value = download
    dedup = MagicMock()
    dedup.check = AsyncMock(return_value=MagicMock(is_duplicate=False, content_hash="h" * 64))
    job = MagicMock(id=uuid.uuid4())
    return IngestionService(db=db, s3_client=s3, deduplicator=dedup), job


async def _ingest(service, job):
    return await service.ingest(job=job, s3_key="tenants/tenant-a/raw/x/notes.txt",
                                source_type="file_upload", source_ref="upload", tenant_id="tenant-a")


@pytest.mark.asyncio
async def test_commit_happens_before_publish_and_publish_is_synchronous():
    order: list = []
    service, job = _service(order)
    producer = MagicMock()
    producer.publish = MagicMock(side_effect=lambda *a, **k: order.append("publish"))  # sync, like the real one
    with patch("app.core.ingestion_service.kafka_producer", producer):
        doc = await _ingest(service, job)
    assert order == ["commit", "publish"]
    topic, event, key = producer.publish.call_args.args
    assert topic == KafkaTopic.INGESTION_RAW and isinstance(event, IngestionRawEvent)
    assert event.tenant_id == "tenant-a" and event.document_id == doc.id and key == str(doc.id)
    assert job.status == "completed"


@pytest.mark.asyncio
async def test_publish_failure_marks_the_job():
    order: list = []
    service, job = _service(order)
    producer = MagicMock()
    producer.publish = MagicMock(side_effect=ConnectionError("broker down"))
    with patch("app.core.ingestion_service.kafka_producer", producer):
        await _ingest(service, job)
    assert job.status == "publish_failed"
    assert job.error == "event_publish_failed: ConnectionError"
    assert order == ["commit", "commit"]


@pytest.mark.asyncio
async def test_failed_ingestion_dead_letters_a_valid_event():
    order: list = []
    service, job = _service(order, download=OSError("s3 unavailable"))
    producer = MagicMock()
    with patch("app.core.ingestion_service.kafka_producer", producer), pytest.raises(OSError):
        await _ingest(service, job)
    topic, event = producer.publish.call_args.args
    assert topic == KafkaTopic.INGESTION_DEADLETTER and isinstance(event, DeadLetterEvent)
    assert (event.reason, event.tenant_id, event.error_type) == ("ingestion_failed", "tenant-a", "OSError")
    assert event.payload["job_id"] == str(job.id)
    assert "s3 unavailable" not in event.model_dump_json()  # only the exception type travels
    assert job.status == "failed"


@pytest.mark.asyncio
async def test_dead_letter_publish_failure_does_not_mask_the_original_error():
    order: list = []
    service, job = _service(order, download=OSError("s3 unavailable"))
    producer = MagicMock()
    producer.publish = MagicMock(side_effect=ConnectionError("broker down"))
    with patch("app.core.ingestion_service.kafka_producer", producer), pytest.raises(OSError):
        await _ingest(service, job)
