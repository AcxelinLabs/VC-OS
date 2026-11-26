"""F02-T05 / NR-07 end to end on real stores: Postgres as ``svc_ingestion`` (RLS), a real Kafka
broker and a real S3-compatible object store (SeaweedFS, tools/ci/test_stores.ps1).

1. A document containing C4 data is quarantined: no text/structure stored, NO indexing event,
   a content-free quarantine event on ``vc.ingestion.quarantined``.
2. An admin decision arrives on ``vc.approval.decided`` (as the approval service publishes it):
   approve → only a MASKED copy is stored and an indexing event is published;
   reject  → the document stays quarantined, nothing is indexed.
3. A clean document follows the normal path.

Needs VCOS_LIVE_TESTS=1, VCOS_TEST_DATABASE_URL, VCOS_TEST_KAFKA_BOOTSTRAP, VCOS_TEST_S3_ENDPOINT.
"""

import json
import os
import uuid

import boto3
from prometheus_client import REGISTRY
import pytest
from kafka import KafkaAdminClient, KafkaConsumer, TopicPartition
from kafka.admin import NewTopic
from sqlalchemy import text

import app.core.ingestion_service as ingestion_module
import app.core.s3_client as s3_module
from app.consumers.approval_decision_consumer import build_consumer
from app.core.ingestion_service import IngestionService
from app.models.ingestion_job import IngestionJob
from shared.db.session import make_tenant_sessionmaker, tenant_session
from shared.events.consumer import TenantEventConsumer
from shared.events.producer import KafkaProducer
from shared.events.schemas import ApprovalDecidedEvent
from shared.events.topics import KafkaTopic
from shared.llm.guard.detectors import detect_c4
from shared.testing_live import require_live
from shared.testing_tenancy import provisioned_admin, service_engine

BUCKET = "vcos-quarantine-test"
C4_DOC = ("Founder background check.\nName: Jordan Example\nSSN: 123-45-6789\n"
          "Payment card on file: 4111 1111 1111 1111\nAcme Robotics raised a $12M Series A.\n").encode()
CLEAN_DOC = b"Acme Robotics board update: ARR $4.2M, 38 employees, runway 18 months.\n"


TOPICS = [KafkaTopic.INGESTION_QUARANTINED, KafkaTopic.INGESTION_RAW, KafkaTopic.APPROVAL_DEADLETTER]


def _ensure_topics():
    admin = KafkaAdminClient(bootstrap_servers=os.environ["VCOS_TEST_KAFKA_BOOTSTRAP"])
    try:
        existing = set(admin.list_topics())
        new = [NewTopic(str(t), num_partitions=1, replication_factor=1) for t in TOPICS if str(t) not in existing]
        if new:
            admin.create_topics(new)
    finally:
        admin.close()


def _offsets(topics):
    c = KafkaConsumer(bootstrap_servers=os.environ["VCOS_TEST_KAFKA_BOOTSTRAP"])
    try:
        tps = [TopicPartition(str(t), 0) for t in topics]
        for tp in tps:
            c.partitions_for_topic(tp.topic)
        return {tp.topic: off for tp, off in c.end_offsets(tps).items()}
    finally:
        c.close()


def _messages_since(topic, start):
    c = KafkaConsumer(bootstrap_servers=os.environ["VCOS_TEST_KAFKA_BOOTSTRAP"], consumer_timeout_ms=5000,
                      value_deserializer=lambda b: json.loads(b))
    try:
        tp = TopicPartition(str(topic), 0)
        c.assign([tp])
        c.seek(tp, start)
        return [m.value for m in c]
    finally:
        c.close()


@pytest.fixture
async def env(monkeypatch):
    require_live("VCOS_TEST_DATABASE_URL", "VCOS_TEST_KAFKA_BOOTSTRAP", "VCOS_TEST_S3_ENDPOINT")
    monkeypatch.setenv("KAFKA_BOOTSTRAP_SERVERS", os.environ["VCOS_TEST_KAFKA_BOOTSTRAP"])
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", os.environ.get("VCOS_TEST_S3_KEY", "vcostest"))
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", os.environ.get("VCOS_TEST_S3_SECRET", "vcostest"))
    monkeypatch.setattr(s3_module, "_ENDPOINT_URL", os.environ["VCOS_TEST_S3_ENDPOINT"])
    monkeypatch.setattr(s3_module, "_BUCKET_NAME", BUCKET)
    _ensure_topics()
    producer = KafkaProducer()                      # real producer, real broker
    monkeypatch.setattr(ingestion_module, "kafka_producer", producer)
    s3 = boto3.client("s3", endpoint_url=os.environ["VCOS_TEST_S3_ENDPOINT"], region_name="us-east-1")
    try:
        s3.create_bucket(Bucket=BUCKET)
    except s3.exceptions.BucketAlreadyOwnedByYou:
        pass
    except Exception as exc:  # noqa: BLE001 — BucketAlreadyExists on some S3 implementations
        if "Bucket" not in type(exc).__name__ and "exist" not in str(exc).lower():
            raise
    admin = await provisioned_admin()
    engine = service_engine("ingestion")
    tenant = f"q-{uuid.uuid4().hex[:8]}"
    try:
        yield {"tenant": tenant, "s3": s3, "factory": make_tenant_sessionmaker(engine), "admin": admin,
               "producer": producer}
    finally:
        producer.close()
        await engine.dispose()
        async with admin.begin() as conn:
            await conn.execute(text("DELETE FROM ingestion_jobs WHERE tenant_id = :t"), {"t": tenant})
            await conn.execute(text("DELETE FROM raw_documents WHERE tenant_id = :t"), {"t": tenant})
        await admin.dispose()


async def _ingest(env, data: bytes, name: str):
    key = f"tenants/{env['tenant']}/raw/{uuid.uuid4()}/{name}"
    env["s3"].put_object(Bucket=BUCKET, Key=key, Body=data)
    async with tenant_session(env["tenant"], env["factory"]) as db:
        job = IngestionJob(tenant_id=env["tenant"], status="pending")
        db.add(job)
        await db.flush()
        doc = await IngestionService(db=db).ingest(job=job, s3_key=key, source_type="file_upload",
                                                   source_ref="upload", tenant_id=env["tenant"])
        return doc.id, job.status


async def _row(env, doc_id):
    async with env["admin"].connect() as conn:
        return (await conn.execute(text(
            "SELECT status, parsed_text, structure_json::text AS structure, quarantine_reasons_json::text AS reasons, "
            "quarantine_decision, quarantine_decided_by FROM raw_documents WHERE id = :id"), {"id": doc_id})).one()


def _decision(env, doc_id, decision):
    return json.loads(ApprovalDecidedEvent(
        tenant_id=env["tenant"], review_item_id=uuid.uuid4(), entity_type="raw_document", entity_id=doc_id,
        action_type="document_quarantine", decision=decision, decided_by="admin-user").model_dump_json())


def _metric(name, labels):
    return REGISTRY.get_sample_value(name, labels) or 0


async def test_c4_document_is_quarantined_and_never_indexed(env):
    before = _offsets([KafkaTopic.INGESTION_QUARANTINED, KafkaTopic.INGESTION_RAW])
    counted = _metric("vcos_documents_quarantined_total", {"source_type": "file_upload", "file_type": "html"})
    doc_id, job_status = await _ingest(env, C4_DOC, "background.txt")
    # .txt is parsed by the html parser; the alert VcosDocumentQuarantined reads this counter
    assert _metric("vcos_documents_quarantined_total", {"source_type": "file_upload", "file_type": "html"}) == counted + 1
    row = await _row(env, doc_id)
    assert (row.status, row.parsed_text, row.structure, job_status) == ("quarantined", None, None, "quarantined")
    assert json.loads(row.reasons) == {"ssn": 1, "card_number": 1}
    notices = [m for m in _messages_since(KafkaTopic.INGESTION_QUARANTINED, before[str(KafkaTopic.INGESTION_QUARANTINED)])
               if m["document_id"] == str(doc_id)]
    assert len(notices) == 1 and notices[0]["codes"] == {"ssn": 1, "card_number": 1}
    assert "123-45-6789" not in json.dumps(notices[0])          # content-free
    indexed = [m for m in _messages_since(KafkaTopic.INGESTION_RAW, before[str(KafkaTopic.INGESTION_RAW)])
               if m["document_id"] == str(doc_id)]
    assert indexed == []


async def test_admin_approval_releases_only_a_masked_copy(env):
    doc_id, _ = await _ingest(env, C4_DOC, "background.txt")
    before = _offsets([KafkaTopic.INGESTION_RAW])[str(KafkaTopic.INGESTION_RAW)]
    consumer = build_consumer(session_factory=env["factory"], publisher=env["producer"].publish,
                              retry_backoff_seconds=0)
    released = _metric("vcos_quarantine_decisions_total", {"decision": "released_masked"})
    assert await consumer.process(_decision(env, doc_id, "approved")) == TenantEventConsumer.PROCESSED
    row = await _row(env, doc_id)
    assert row.status == "parsed" and row.quarantine_decision == "released_masked"
    assert _metric("vcos_quarantine_decisions_total", {"decision": "released_masked"}) == released + 1
    assert row.quarantine_decided_by == "admin-user"
    assert "[REDACTED:SSN]" in row.parsed_text and "[REDACTED:CARD]" in row.parsed_text
    assert "123-45-6789" not in row.parsed_text and "Series A" in row.parsed_text
    assert not detect_c4(row.parsed_text)
    indexed = [m for m in _messages_since(KafkaTopic.INGESTION_RAW, before) if m["document_id"] == str(doc_id)]
    assert len(indexed) == 1 and indexed[0]["tenant_id"] == env["tenant"]
    # redelivery of the same decision changes nothing
    assert await consumer.process(_decision(env, doc_id, "approved")) == TenantEventConsumer.PROCESSED
    assert len([m for m in _messages_since(KafkaTopic.INGESTION_RAW, before) if m["document_id"] == str(doc_id)]) == 1


async def test_admin_rejection_keeps_it_quarantined(env):
    doc_id, _ = await _ingest(env, C4_DOC, "background.txt")
    consumer = build_consumer(session_factory=env["factory"], publisher=env["producer"].publish,
                              retry_backoff_seconds=0)
    assert await consumer.process(_decision(env, doc_id, "rejected")) == TenantEventConsumer.PROCESSED
    row = await _row(env, doc_id)
    assert (row.status, row.parsed_text, row.quarantine_decision) == ("quarantined", None, "kept")


async def test_decision_for_another_tenants_document_does_nothing(env):
    doc_id, _ = await _ingest(env, C4_DOC, "background.txt")
    consumer = build_consumer(session_factory=env["factory"], publisher=env["producer"].publish,
                              retry_backoff_seconds=0)
    foreign = {**_decision(env, doc_id, "approved"), "tenant_id": f"other-{uuid.uuid4().hex[:6]}"}
    assert await consumer.process(foreign) == TenantEventConsumer.PROCESSED     # RLS: not visible
    assert (await _row(env, doc_id)).status == "quarantined"


async def test_clean_document_is_indexed_normally(env):
    before = _offsets([KafkaTopic.INGESTION_RAW])[str(KafkaTopic.INGESTION_RAW)]
    doc_id, job_status = await _ingest(env, CLEAN_DOC, "update.txt")
    row = await _row(env, doc_id)
    assert (row.status, job_status, row.reasons) == ("parsed", "completed", None)
    assert "ARR $4.2M" in row.parsed_text
    assert [m["document_id"] for m in _messages_since(KafkaTopic.INGESTION_RAW, before)].count(str(doc_id)) == 1
