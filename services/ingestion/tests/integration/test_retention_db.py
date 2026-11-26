"""F29-NR-16: retention in the ingestion service — real Postgres (svc_ingestion under RLS), the real
S3-compatible store and the real Kafka broker for ``vc.document.deleted``.

Needs VCOS_LIVE_TESTS=1, VCOS_TEST_DATABASE_URL, VCOS_TEST_S3_ENDPOINT, VCOS_TEST_KAFKA_BOOTSTRAP.
"""

import json
import os
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import boto3
import pytest
import pytest_asyncio
from sqlalchemy import text

import app.core.s3_client as s3_module
from app.core.retention import RetentionJob, build_settings_consumer
from shared.db.session import make_tenant_sessionmaker
from shared.events.consumer import TenantEventConsumer
from shared.testing_live import require_live
from shared.testing_tenancy import provisioned_admin, service_engine

BUCKET = "vcos-retention-test"
PLATFORM = "vcos-platform"
NOW = datetime.now(timezone.utc)


@pytest_asyncio.fixture
async def env(monkeypatch):
    require_live("VCOS_TEST_DATABASE_URL", "VCOS_TEST_S3_ENDPOINT", "VCOS_TEST_KAFKA_BOOTSTRAP")
    monkeypatch.setenv("PLATFORM_TENANT_ID", PLATFORM)
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", os.environ.get("VCOS_TEST_S3_KEY", "vcostest"))
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", os.environ.get("VCOS_TEST_S3_SECRET", "vcostest"))
    monkeypatch.setattr(s3_module, "_ENDPOINT_URL", os.environ["VCOS_TEST_S3_ENDPOINT"])
    monkeypatch.setattr(s3_module, "_BUCKET_NAME", BUCKET)
    s3 = boto3.client("s3", endpoint_url=os.environ["VCOS_TEST_S3_ENDPOINT"], region_name="us-east-1")
    try:
        s3.create_bucket(Bucket=BUCKET)
    except Exception as exc:  # noqa: BLE001 — already exists
        if "exist" not in str(exc).lower() and "Owned" not in type(exc).__name__:
            raise
    admin = await provisioned_admin()
    engine = service_engine("ingestion")
    a, b = f"vc-{uuid.uuid4().hex[:8]}", f"vc-{uuid.uuid4().hex[:8]}"
    s = f"startup-sandbox:{uuid.uuid4().hex[:8]}"
    docs = {}
    async with admin.begin() as conn:
        for name, tenant, age, doc_type in (("a_old", a, 40, "document"), ("a_new", a, 5, "document"),
                                            ("b_old", b, 400, "document"), ("a_policy", a, 400, "fund_policy"),
                                            ("s_old", s, 400, "pitch_deck")):
            doc_id, key = uuid.uuid4(), f"tenants/{tenant}/raw/{uuid.uuid4()}/{name}.pdf"
            s3.put_object(Bucket=BUCKET, Key=key, Body=b"%PDF-1.4 retention test")
            await conn.execute(text(
                "INSERT INTO raw_documents (id, tenant_id, source_type, source_ref, s3_key, file_type, parsed_text, "
                "metadata_json, content_hash, status, created_at, doc_type) VALUES (:id, :t, 'file_upload', 'upload', "
                ":k, 'pdf', 'text', '{}', :h, 'parsed', :c, :dt)"),
                {"id": doc_id, "t": tenant, "k": key, "h": uuid.uuid4().hex * 2, "c": NOW - timedelta(days=age),
                 "dt": doc_type})
            docs[name] = (doc_id, key)
    factory = make_tenant_sessionmaker(engine)
    settings = build_settings_consumer(session_factory=factory, publisher=MagicMock(), platform_sessions=factory)
    try:
        yield dict(s3=s3, admin=admin, factory=factory, a=a, b=b, s=s, docs=docs, settings=settings)
    finally:
        await engine.dispose()
        async with admin.begin() as conn:
            await conn.execute(text("DELETE FROM raw_documents WHERE tenant_id IN (:a, :b, :s)"), {"a": a, "b": b, "s": s})
            await conn.execute(text("DELETE FROM retention_schedules WHERE subject_tenant_id IN (:a, :b, :s)"),
                               {"a": a, "b": b, "s": s})
        await admin.dispose()
        for _, key in docs.values():
            s3.delete_object(Bucket=BUCKET, Key=key)


def _settings(tenant, version, days):
    return {"tenant_id": tenant, "version": version, "ai_policy": "default", "retention_days": days,
            "web_research_enabled": True, "changed_by": "admin-1"}


def _exists(env, key) -> bool:
    try:
        env["s3"].head_object(Bucket=BUCKET, Key=key)
        return True
    except Exception:  # noqa: BLE001
        return False


async def _doc_ids(env, tenant):
    async with env["admin"].connect() as conn:
        return set((await conn.execute(text("SELECT id FROM raw_documents WHERE tenant_id = :t"), {"t": tenant})).scalars())


@pytest.mark.asyncio
async def test_schedule_follows_the_newest_settings(env):
    a = env["a"]
    assert await env["settings"].process(_settings(a, 2, 30)) == TenantEventConsumer.PROCESSED
    assert await env["settings"].process(_settings(a, 1, 7)) == TenantEventConsumer.PROCESSED       # older: ignored
    job = RetentionJob(sessions=env["factory"], publish=MagicMock())
    assert (a, 30) in await job.schedules()
    assert await env["settings"].process(_settings(a, 3, None)) == TenantEventConsumer.PROCESSED    # turned off
    assert a not in {t for t, _ in await job.schedules()}


@pytest.mark.asyncio
async def test_old_documents_are_deleted_with_their_files_and_announced_on_kafka(env, monkeypatch):
    from kafka import KafkaConsumer, TopicPartition

    from shared.events.producer import KafkaProducer

    a, b, docs = env["a"], env["b"], env["docs"]
    await env["settings"].process(_settings(a, 1, 30))
    monkeypatch.setenv("KAFKA_BOOTSTRAP_SERVERS", os.environ["VCOS_TEST_KAFKA_BOOTSTRAP"])
    producer = KafkaProducer()
    reader = KafkaConsumer(bootstrap_servers=os.environ["VCOS_TEST_KAFKA_BOOTSTRAP"], enable_auto_commit=False,
                           value_deserializer=lambda v: json.loads(v.decode("utf-8")))
    tp = TopicPartition("vc.document.deleted", 0)
    try:
        start = reader.end_offsets([tp]).get(tp, 0) if "vc.document.deleted" in reader.topics() else 0
        report = await RetentionJob(sessions=env["factory"], publish=producer.publish).run_once(NOW)
        assert report.deleted >= 1 and env["a"] not in report.failed_tenants

        assert await _doc_ids(env, a) == {docs["a_new"][0], docs["a_policy"][0]}   # only the old one went; policy kept
        assert not _exists(env, docs["a_old"][1]) and _exists(env, docs["a_new"][1])
        assert await _doc_ids(env, b) == {docs["b_old"][0]} and _exists(env, docs["b_old"][1])   # no schedule

        reader.assign([tp])
        reader.seek(tp, start)
        mine = []
        for _ in range(20):
            for records in reader.poll(timeout_ms=1000).values():
                mine += [r.value for r in records if r.value.get("tenant_id") == a]
            if mine:
                break
        assert [(m["document_id"], m["reason"]) for m in mine] == [(str(docs["a_old"][0]), "retention")]
        assert set(mine[0]) <= {"event_id", "tenant_id", "occurred_at", "document_id", "reason"}   # ids only
    finally:
        producer.close()
        reader.close()

    again = await RetentionJob(sessions=env["factory"], publish=MagicMock()).run_once(NOW)          # idempotent
    assert again.failed_tenants == [] and await _doc_ids(env, a) == {docs["a_new"][0], docs["a_policy"][0]}


@pytest.mark.asyncio
async def test_a_failed_announcement_keeps_the_row_for_the_next_run(env):
    a, docs = env["a"], env["docs"]
    await env["settings"].process(_settings(a, 1, 30))

    def broken(*_args, **_kw):
        raise RuntimeError("broker down")

    report = await RetentionJob(sessions=env["factory"], publish=broken).run_once(NOW)
    assert report.failed_tenants == [a]
    assert docs["a_old"][0] in await _doc_ids(env, a)                         # row kept → derived data kept in sync
    sent = MagicMock()
    await RetentionJob(sessions=env["factory"], publish=sent).run_once(NOW)
    assert docs["a_old"][0] not in await _doc_ids(env, a)
    assert sent.call_args.args[1].document_id == docs["a_old"][0]


@pytest.mark.asyncio
async def test_policies_and_startup_workspaces_are_never_deleted_by_retention(env):
    """F30-NR-20/22 (owner decisions D7/D8, 2026-11-22)."""
    a, s, docs = env["a"], env["s"], env["docs"]
    await env["settings"].process(_settings(a, 1, 30))
    await env["settings"].process(_settings(s, 1, 30))       # a schedule from before the rule existed
    sent = MagicMock()
    job = RetentionJob(sessions=env["factory"], publish=sent)
    assert s not in {t for t, _ in await job.schedules()}
    await job.run_once(NOW)
    assert docs["a_policy"][0] in await _doc_ids(env, a) and _exists(env, docs["a_policy"][1])
    assert await _doc_ids(env, s) == {docs["s_old"][0]} and _exists(env, docs["s_old"][1])
    announced = {c.args[1].document_id for c in sent.call_args_list}
    assert docs["a_policy"][0] not in announced and docs["s_old"][0] not in announced