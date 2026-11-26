"""F01-T08: shared tenant-aware Kafka consumer.

Unit part: event validation, deserialisation, and the poll loop's commit/seek behaviour
with a fake Kafka consumer. Database part (VCOS_TEST_DATABASE_URL): the handler's session
is bound to the event's tenant.
"""

import asyncio
import os
import uuid
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from kafka.structs import TopicPartition
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from shared.db.session import make_tenant_sessionmaker
from shared.events.consumer import (
    InvalidEvent,
    TenantEventConsumer,
    _Undecodable,
    parse_tenant_event,
    safe_json_deserializer,
)
from shared.events.schemas import DeadLetterEvent, IngestionRawEvent

DB_URL = os.environ.get("VCOS_TEST_DATABASE_URL")
needs_db = pytest.mark.skipif(not DB_URL, reason="VCOS_TEST_DATABASE_URL not set")


def _raw(tenant="tenant-a", **over):
    raw = {"tenant_id": tenant, "document_id": str(uuid.uuid4()), "source_type": "file_upload",
           "source_ref": "upload", "s3_key": "k", "file_type": "pdf"}
    raw.update(over)
    return raw


def _consumer(handler=None, publisher=None, **kw):
    async def _noop(event, db):
        return None

    return TenantEventConsumer(topic="vc.ingestion.raw", group_id="g", event_model=IngestionRawEvent,
                               handler=handler or _noop, dead_letter_topic="vc.ingestion.deadletter",
                               publisher=publisher or MagicMock(), retry_backoff_seconds=0, **kw)


# ------------------------------------------------------------------ validation
@pytest.mark.parametrize("raw, reason", [
    ([1, 2], "not_a_json_object"),
    (_Undecodable(b"\xff\xfe"), "not_a_json_object"),
    ({k: v for k, v in _raw().items() if k != "tenant_id"}, "missing_tenant_id"),
    (_raw(tenant=""), "missing_tenant_id"),
    (_raw(tenant="  "), "missing_tenant_id"),
    (_raw(tenant=123), "missing_tenant_id"),
    (_raw(document_id="not-a-uuid"), "schema_invalid"),
])
def test_invalid_events_are_rejected_with_reason(raw, reason):
    with pytest.raises(InvalidEvent) as exc:
        parse_tenant_event(raw, IngestionRawEvent)
    assert exc.value.reason == reason


def test_valid_event_parses():
    assert parse_tenant_event(_raw(), IngestionRawEvent).tenant_id == "tenant-a"


def test_deserializer_never_raises():
    assert safe_json_deserializer(b'{"a": 1}') == {"a": 1}
    bad = safe_json_deserializer(b"\xff not json")
    assert isinstance(bad, _Undecodable) and "not json" in bad.preview


def test_undecodable_message_is_dead_lettered_with_preview_only():
    publisher = MagicMock()
    outcome = asyncio.run(_consumer(publisher=publisher).process(safe_json_deserializer(b"\xffgarbage"), offset=4))
    assert outcome == TenantEventConsumer.DEAD_LETTERED
    dead: DeadLetterEvent = publisher.call_args.args[1]
    assert dead.reason == "not_a_json_object" and set(dead.payload) == {"undecodable_preview"}


# ------------------------------------------------------------------ poll loop
class FakeKafka:
    def __init__(self, batches):
        self.batches = list(batches)
        self.commits, self.seeks = [], []

    def poll(self, timeout_ms):
        return self.batches.pop(0) if self.batches else {}

    def commit(self, offsets):
        self.commits.extend((tp.partition, om.offset) for tp, om in offsets.items())

    def seek(self, tp, offset):
        self.seeks.append((tp.partition, offset))


def _msgs(tp, offsets):
    return [SimpleNamespace(value={"o": o}, partition=tp.partition, offset=o) for o in offsets]


def _run_once_with(outcomes_by_offset, batches):
    consumer = _consumer()

    async def fake_process(raw, *, partition=None, offset=None):
        outcome = outcomes_by_offset[offset]
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    consumer.process = fake_process
    kafka = FakeKafka(batches)
    loop = asyncio.new_event_loop()
    try:
        consumer.run_once(kafka, loop)
    finally:
        loop.close()
    return kafka


def test_commits_each_message_after_success_or_dead_letter():
    tp = TopicPartition("vc.ingestion.raw", 0)
    kafka = _run_once_with({10: "processed", 11: "dead_lettered"}, [{tp: _msgs(tp, [10, 11])}])
    assert kafka.commits == [(0, 11), (0, 12)] and kafka.seeks == []


def test_retry_seeks_back_and_does_not_commit_or_process_later_messages():
    tp = TopicPartition("vc.ingestion.raw", 0)
    kafka = _run_once_with({10: "processed", 11: "retry", 12: "processed"}, [{tp: _msgs(tp, [10, 11, 12])}])
    assert kafka.commits == [(0, 11)]  # only offset 10 done
    assert kafka.seeks == [(0, 11)]   # 11 (and 12) will be re-delivered


def test_failure_while_dead_lettering_is_not_committed():
    tp = TopicPartition("vc.ingestion.raw", 0)
    kafka = _run_once_with({5: ConnectionError("kafka down")}, [{tp: _msgs(tp, [5])}])
    assert kafka.commits == [] and kafka.seeks == [(0, 5)]


def test_other_partitions_continue_when_one_retries():
    tp0, tp1 = TopicPartition("vc.ingestion.raw", 0), TopicPartition("vc.ingestion.raw", 1)
    kafka = _run_once_with({1: "retry", 2: "processed"}, [{tp0: _msgs(tp0, [1]), tp1: _msgs(tp1, [2])}])
    assert kafka.commits == [(1, 3)] and kafka.seeks == [(0, 1)]


# ------------------------------------------------------------------ database
@needs_db
@pytest.mark.asyncio
async def test_handler_session_is_bound_to_the_event_tenant():
    engine = create_async_engine(DB_URL)
    seen = []

    async def handler(event, db):
        seen.append((await db.execute(text("SELECT current_setting('app.current_tenant', true)"))).scalar())

    try:
        consumer = _consumer(handler=handler, session_factory=make_tenant_sessionmaker(engine))
        assert await consumer.process(_raw(tenant="tenant-x")) == TenantEventConsumer.PROCESSED
        assert await consumer.process(_raw(tenant="tenant-y")) == TenantEventConsumer.PROCESSED
    finally:
        await engine.dispose()
    assert seen == ["tenant-x", "tenant-y"]


@pytest.mark.asyncio
async def test_consumer_thread_never_shares_the_app_pool_across_event_loops(monkeypatch):
    """F02-T08 regression (real Postgres): a consumer thread that used the app's shared asyncpg
    pool left loop-bound connections in it, and the next HTTP request failed with "Future attached
    to a different loop". The thread now gets its own engine; the app pool keeps working."""
    import threading

    import shared.db.session as session_module
    from shared.testing_live import require_live
    from shared.testing_tenancy import service_engine

    require_live("VCOS_TEST_DATABASE_URL")
    app_engine = service_engine("rag", pool_size=1, max_overflow=0)      # one connection: always reused
    monkeypatch.setattr(session_module, "engine", app_engine)
    app_factory = make_tenant_sessionmaker(app_engine)
    monkeypatch.setattr(session_module, "TenantSessionLocal", app_factory)

    async def app_query():
        async with session_module.tenant_session("loop-check", app_factory) as db:
            return (await db.execute(text("SELECT 1"))).scalar()

    assert await app_query() == 1                                          # app loop opens the connection
    handled, binds = threading.Event(), []

    async def handler(event, db):
        binds.append(db.bind)
        assert (await db.execute(text("SELECT 1"))).scalar() == 1
        handled.set()

    class OneMessage:          # Kafka seam: one record, then nothing (the DB side is real)
        def __init__(self):
            self.sent = False

        def poll(self, timeout_ms=0):
            if self.sent:
                return {}
            self.sent = True
            return {TopicPartition("t", 0): [SimpleNamespace(value=_raw("loop-check"), partition=0, offset=0)]}

        def commit(self, offsets):
            pass

        def close(self):
            pass

    cleaned = []

    async def cleanup():                         # runs on the consumer's own loop when it stops
        cleaned.append(threading.get_ident())

    consumer = TenantEventConsumer(topic="t", group_id="g", event_model=IngestionRawEvent, handler=handler,
                                   dead_letter_topic="dlq", session_factory=app_factory,
                                   consumer_factory=OneMessage, poll_timeout_ms=50, cleanup=cleanup)
    consumer.start()
    try:
        assert await asyncio.to_thread(handled.wait, 30)
    finally:
        consumer.stop()
    assert binds and binds[0] is not app_engine                              # the thread used its own engine
    assert consumer.session_factory is app_factory                           # restored after stop
    assert cleaned and cleaned[0] != threading.get_ident()                   # cleanup ran on the consumer thread
    assert await app_query() == 1                                           # the app pool still works
    await app_engine.dispose()


def test_consumer_keeps_retrying_until_the_broker_is_reachable():
    """F17 finding 2026-11-21: one connection timeout at service start used to stop the consumer for
    good while the service stayed "healthy". Broker refusals are scripted (failure path only)."""
    import threading

    from shared.events.consumer import TenantEventConsumer
    from shared.events.schemas import IngestionRawEvent
    from shared.observability.metrics import KAFKA_CONSUMER_CONNECTED

    attempts, polled = [], threading.Event()

    class _Connected:
        def poll(self, timeout_ms=0):
            polled.set()
            return {}

        def close(self):
            pass

    def factory():
        attempts.append(1)
        if len(attempts) < 3:
            raise TimeoutError("broker not reachable yet")
        return _Connected()

    consumer = TenantEventConsumer(topic="vc.test.retry", group_id="g", event_model=IngestionRawEvent,
                                   handler=None, dead_letter_topic="dlq", consumer_factory=factory,
                                   session_factory=object(), retry_backoff_seconds=0.05)
    consumer.start()
    try:
        assert polled.wait(10), "consumer never connected after the broker came back"
        assert len(attempts) == 3
        assert KAFKA_CONSUMER_CONNECTED.labels(topic="vc.test.retry")._value.get() == 1
    finally:
        consumer.stop()
    assert KAFKA_CONSUMER_CONNECTED.labels(topic="vc.test.retry")._value.get() == 0
