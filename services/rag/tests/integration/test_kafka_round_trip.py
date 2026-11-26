"""F01-T08 / SYS-T14: live Kafka round trip.

Real broker + real Postgres (RLS, role ``svc_rag``): the shared producer publishes an
IngestionRawEvent exactly as ingestion does; the RAG consumer thread picks it up, loads
the document through a tenant-bound session and calls indexing. A message without a
tenant and a non-JSON message land on the dead-letter topic; all three offsets are
committed.

Needs VCOS_TEST_KAFKA_BOOTSTRAP (a THROWAWAY broker — the test uses the real topic names)
and VCOS_TEST_DATABASE_URL. Skipped otherwise.
"""

import json
import os
import time
import uuid
from unittest.mock import AsyncMock

import pytest
import pytest_asyncio
from kafka import KafkaAdminClient, KafkaConsumer, KafkaProducer as RawProducer, TopicPartition
from kafka.admin import NewTopic
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from app.consumers.ingestion_consumer import CONSUMER_GROUP_ID, IngestionConsumer
from shared.db.provision import provision
from shared.db.roles import SERVICE_TABLES
from shared.db.session import make_tenant_sessionmaker
from shared.events.producer import KafkaProducer
from shared.events.schemas import IngestionRawEvent
from shared.events.topics import KafkaTopic

KAFKA = os.environ.get("VCOS_TEST_KAFKA_BOOTSTRAP")
DB_URL = os.environ.get("VCOS_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not (KAFKA and DB_URL), reason="VCOS_TEST_KAFKA_BOOTSTRAP / VCOS_TEST_DATABASE_URL not set")
SVC_PW = {s: f"{s.replace('-', '_')}_test_only" for s in SERVICE_TABLES}
RAW, DLQ = str(KafkaTopic.INGESTION_RAW), str(KafkaTopic.INGESTION_DEADLETTER)


def _ensure_topics():
    admin = KafkaAdminClient(bootstrap_servers=KAFKA)
    try:
        existing = set(admin.list_topics())
        new = [NewTopic(t, num_partitions=1, replication_factor=1) for t in (RAW, DLQ) if t not in existing]
        if new:
            admin.create_topics(new)
    finally:
        admin.close()


def _end_offset(topic: str) -> int:
    c = KafkaConsumer(bootstrap_servers=KAFKA)
    try:
        tp = TopicPartition(topic, 0)
        return c.end_offsets([tp])[tp]
    finally:
        c.close()


@pytest_asyncio.fixture
async def seeded():
    admin = create_async_engine(DB_URL, hide_parameters=True)
    async with admin.begin() as conn:
        await provision(conn, "owner_test_only", SVC_PW)
    tenant, doc_id = f"kafka-{uuid.uuid4().hex[:8]}", uuid.uuid4()
    async with admin.begin() as conn:
        await conn.execute(text(
            "INSERT INTO raw_documents (id, tenant_id, source_type, source_ref, s3_key, file_type, parsed_text, "
            "metadata_json, content_hash, status, doc_type, sensitivity) VALUES (:id, :t, 'file_upload', 'upload', "
            "'k', 'pdf', 'Seed round notes', '{}', :h, 'parsed', 'report', 'confidential')"),
            {"id": doc_id, "t": tenant, "h": uuid.uuid4().hex * 2})
    yield tenant, doc_id
    async with admin.begin() as conn:
        await conn.execute(text("DELETE FROM raw_documents WHERE id = :id"), {"id": doc_id})
    await admin.dispose()


@pytest.mark.asyncio
async def test_publish_consume_index_and_dead_letter(seeded, monkeypatch):
    tenant, doc_id = seeded
    monkeypatch.setenv("KAFKA_BOOTSTRAP_SERVERS", KAFKA)
    _ensure_topics()
    dlq_start, raw_start = _end_offset(DLQ), _end_offset(RAW)

    producer = KafkaProducer()  # the shared producer ingestion uses
    rag_engine = create_async_engine(make_url(DB_URL).set(username="svc_rag", password=SVC_PW["rag"]))
    rag_service = AsyncMock()
    group = f"{CONSUMER_GROUP_ID}-test-{uuid.uuid4().hex[:6]}"
    # Start the new group at the topic's current end: the topic keeps every earlier run's messages,
    # and replaying them from "earliest" made this test slower each run (timed out 2026-11-20).
    from kafka.structs import OffsetAndMetadata

    seeker = KafkaConsumer(bootstrap_servers=KAFKA, group_id=group, enable_auto_commit=False)
    seeker.commit({TopicPartition(RAW, 0): OffsetAndMetadata(raw_start, "", -1)})
    seeker.close()
    consumer = IngestionConsumer(
        rag_service=rag_service, db_session_factory=make_tenant_sessionmaker(rag_engine),
        group_id=group, bootstrap_servers=KAFKA, publisher=lambda topic, ev: producer.publish(topic, ev),
        retry_backoff_seconds=0.2, poll_timeout_ms=200,
    )
    consumer.start()
    try:
        producer.publish(KafkaTopic.INGESTION_RAW, IngestionRawEvent(
            tenant_id=tenant, document_id=doc_id, source_type="file_upload", source_ref="upload",
            s3_key="k", file_type="pdf"), key=str(doc_id))
        raw = RawProducer(bootstrap_servers=KAFKA)
        no_tenant = {"document_id": str(uuid.uuid4()), "source_type": "x", "source_ref": "x", "s3_key": "x", "file_type": "x"}
        raw.send(RAW, json.dumps(no_tenant).encode())
        raw.send(RAW, b"\xff not json at all")
        raw.flush()
        raw.close()

        deadline = time.time() + 45
        while time.time() < deadline and not rag_service.index_document.await_count:
            time.sleep(0.3)
        assert rag_service.index_document.await_count == 1
        kwargs = rag_service.index_document.await_args.kwargs
        assert kwargs["tenant_id"] == tenant and kwargs["document_id"] == str(doc_id)
        assert kwargs["parsed_content"]["text"] == "Seed round notes"

        reader = KafkaConsumer(bootstrap_servers=KAFKA, auto_offset_reset="earliest", consumer_timeout_ms=15000,
                               value_deserializer=lambda b: json.loads(b.decode()))
        tp = TopicPartition(DLQ, 0)
        reader.assign([tp])
        reader.seek(tp, dlq_start)
        # Dead letters of THIS test's two bad messages, identified by their source offsets. Other
        # consumers of the topic (e.g. the e2e stack's rag service, its own group) dead-letter the same
        # messages too — correct per-group behaviour, found 2026-11-20 — so duplicates are expected.
        mine = {raw_start + 1: "missing_tenant_id", raw_start + 2: "not_a_json_object"}
        seen = {}
        for msg in reader:
            if msg.value.get("source_topic") == RAW and msg.value.get("offset") in mine:
                seen[msg.value["offset"]] = msg.value["reason"]
            if len(seen) == 2:
                break
        reader.close()
        assert seen == mine

        # all three messages committed by the consumer group
        check = KafkaConsumer(bootstrap_servers=KAFKA, group_id=group, enable_auto_commit=False)
        committed = None
        deadline = time.time() + 15
        while time.time() < deadline:
            committed = check.committed(TopicPartition(RAW, 0))
            if committed == raw_start + 3:
                break
            time.sleep(0.3)
        check.close()
        assert committed == raw_start + 3
    finally:
        consumer.stop()
        producer.close()
        await rag_engine.dispose()
