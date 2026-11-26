"""Tenant-aware Kafka consumer (specs F01-T08, requirement F01-NR-08).

Every event handler runs inside a database session bound to the event envelope's
``tenant_id`` (``shared.db.session.tenant_session``), so Postgres row-level security
(F01-T05) applies to consumers exactly as to API requests. Events that cannot be
attributed to a tenant are never processed: they go to the dead-letter topic.

Delivery: at-least-once. Offsets are committed per message, only after the handler
succeeded or the message was dead-lettered. A failing handler is retried by seeking back
to the message (``max_attempts`` in total, with backoff); after that the message is
dead-lettered with reason ``processing_failed`` so one poison message cannot block a
partition forever. If even dead-lettering fails, nothing is committed and the message is
retried.

Logs carry topic/partition/offset/reason/tenant only — never payload content.
"""

from __future__ import annotations

import asyncio
import json
import threading
import time
from collections.abc import Awaitable, Callable
from typing import Any, Generic, TypeVar

from pydantic import BaseModel, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from shared.db.session import tenant_session
from shared.events.schemas import BaseEvent, DeadLetterEvent
from shared.utils.logging import get_logger

logger = get_logger(__name__)

E = TypeVar("E", bound=BaseEvent)
Handler = Callable[[Any, AsyncSession], Awaitable[None]]
Publisher = Callable[[str, BaseModel], None]

MAX_PAYLOAD_PREVIEW = 1024


class _Undecodable:
    """Value deserializer result for bytes that are not UTF-8 JSON."""

    def __init__(self, raw: bytes) -> None:
        self.preview = raw[:MAX_PAYLOAD_PREVIEW].decode("utf-8", errors="replace")


def safe_json_deserializer(raw: bytes) -> Any:
    """Never raise inside ``poll()`` — a bad message must be dead-lettered, not crash the loop."""
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return _Undecodable(raw)


class InvalidEvent(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def parse_tenant_event(raw: Any, model: type[E]) -> E:
    """Validate an event and require a non-blank tenant id (fail closed)."""
    if not isinstance(raw, dict):
        raise InvalidEvent("not_a_json_object")
    tenant = raw.get("tenant_id")
    if not isinstance(tenant, str) or not tenant.strip():
        raise InvalidEvent("missing_tenant_id")
    try:
        return model.model_validate(raw)
    except ValidationError as exc:
        raise InvalidEvent("schema_invalid") from exc


def _default_publisher(topic: str, event: BaseModel) -> None:
    from shared.events.producer import kafka_producer

    kafka_producer.publish(topic, event)  # type: ignore[arg-type]


class TenantEventConsumer(Generic[E]):
    """Consume one topic; run ``handler(event, tenant_bound_session)`` per valid event."""

    PROCESSED = "processed"
    DEAD_LETTERED = "dead_lettered"
    RETRY = "retry"

    def __init__(
        self,
        *,
        topic: str,
        group_id: str,
        event_model: type[E],
        handler: Handler,
        dead_letter_topic: str,
        session_factory: async_sessionmaker[AsyncSession] | None = None,
        publisher: Publisher | None = None,
        max_attempts: int = 3,
        retry_backoff_seconds: float = 1.0,
        bootstrap_servers: str | None = None,
        consumer_factory: Callable[[], Any] | None = None,
        poll_timeout_ms: int = 1000,
        cleanup: Callable[[], Any] | None = None,
    ) -> None:
        if max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")
        self.topic = topic
        self.group_id = group_id
        self.event_model = event_model
        self.handler = handler
        self.dead_letter_topic = dead_letter_topic
        self.session_factory = session_factory
        self.publisher = publisher or _default_publisher
        self.max_attempts = max_attempts
        self.retry_backoff_seconds = retry_backoff_seconds
        self.bootstrap_servers = bootstrap_servers
        self.consumer_factory = consumer_factory
        self.poll_timeout_ms = poll_timeout_ms
        # Async coroutine function run on THIS consumer's loop when it stops: closes loop-bound
        # clients (Redis, httpx, Qdrant) the handler created on that loop.
        self.cleanup = cleanup
        self._attempts: dict[tuple[str, int, int], int] = {}
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    # ------------------------------------------------------------------ per message
    async def process(self, raw: Any, *, partition: int | None = None, offset: int | None = None) -> str:
        """Process one message value. Returns PROCESSED, DEAD_LETTERED or RETRY."""
        try:
            event = parse_tenant_event(raw, self.event_model)
        except InvalidEvent as exc:
            self._dead_letter(raw, exc.reason, partition=partition, offset=offset)
            return self.DEAD_LETTERED

        key = (self.topic, partition if partition is not None else -1, offset if offset is not None else -1)
        try:
            async with tenant_session(event.tenant_id, self.session_factory) as db:
                await self.handler(event, db)
        except Exception as exc:  # noqa: BLE001 — any handler failure is retried, then dead-lettered
            attempts = self._attempts.get(key, 0) + 1
            self._attempts[key] = attempts
            logger.warning("event_handler_failed", topic=self.topic, partition=partition, offset=offset,
                           tenant=event.tenant_id, attempt=attempts, error_type=type(exc).__name__)
            if attempts < self.max_attempts:
                return self.RETRY
            self._dead_letter(raw, "processing_failed", partition=partition, offset=offset,
                              tenant_id=event.tenant_id, attempts=attempts, error_type=type(exc).__name__)
            self._attempts.pop(key, None)
            return self.DEAD_LETTERED
        self._attempts.pop(key, None)
        return self.PROCESSED

    def _dead_letter(self, raw: Any, reason: str, *, partition, offset, tenant_id: str | None = None,
                     attempts: int = 1, error_type: str | None = None) -> None:
        if isinstance(raw, dict):
            payload = raw
            candidate = raw.get("tenant_id")
            # only a usable tenant id is recorded (blank / non-string → None)
            tenant_id = tenant_id or (candidate.strip() if isinstance(candidate, str) and candidate.strip() else None)
        elif isinstance(raw, _Undecodable):
            payload = {"undecodable_preview": raw.preview}
        else:
            payload = {"non_object_preview": json.dumps(raw, default=str)[:MAX_PAYLOAD_PREVIEW]}
        event = DeadLetterEvent(source_topic=self.topic, reason=reason, tenant_id=tenant_id or None,
                                partition=partition, offset=offset, attempts=attempts,
                                error_type=error_type, payload=payload)
        self.publisher(self.dead_letter_topic, event)  # raises → caller does not commit
        logger.warning("event_dead_lettered", topic=self.topic, partition=partition, offset=offset,
                       reason=reason, tenant=tenant_id)

    # ------------------------------------------------------------------ poll loop
    def _make_consumer(self):
        if self.consumer_factory is not None:
            return self.consumer_factory()
        import os

        from kafka import KafkaConsumer

        return KafkaConsumer(
            self.topic,
            bootstrap_servers=self.bootstrap_servers or os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092"),
            group_id=self.group_id,
            auto_offset_reset="earliest",
            enable_auto_commit=False,
            value_deserializer=safe_json_deserializer,
        )

    def run_once(self, consumer, loop: asyncio.AbstractEventLoop) -> int:
        """Poll once and process the batch. Returns the number of messages committed."""
        from kafka.structs import OffsetAndMetadata

        committed = 0
        records = consumer.poll(timeout_ms=self.poll_timeout_ms)
        for tp, messages in records.items():
            for message in messages:
                try:
                    outcome = loop.run_until_complete(
                        self.process(message.value, partition=message.partition, offset=message.offset))
                except Exception as exc:  # noqa: BLE001 — e.g. dead-letter publish failed
                    logger.error("event_processing_error", topic=self.topic, partition=message.partition,
                                 offset=message.offset, error_type=type(exc).__name__)
                    outcome = self.RETRY
                if outcome == self.RETRY:
                    consumer.seek(tp, message.offset)  # re-deliver this message and the rest
                    time.sleep(self.retry_backoff_seconds)
                    break
                consumer.commit({tp: OffsetAndMetadata(message.offset + 1, "", -1)})
                committed += 1
        return committed

    def _run(self) -> None:
        from shared.db.session import TenantSessionLocal, thread_tenant_sessionmaker

        loop = asyncio.new_event_loop()
        consumer = None
        configured, own_engine = self.session_factory, None
        if configured is None or configured is TenantSessionLocal:
            # The app's shared pool must not be used from this thread's loop (asyncpg connections
            # are loop-bound): this thread gets its own engine, disposed on its own loop below.
            self.session_factory, own_engine = thread_tenant_sessionmaker()
        from shared.observability.metrics import KAFKA_CONSUMER_CONNECTED

        try:
            # Keep trying to connect until stopped: a broker that is down when the service boots must
            # not leave the service "healthy" but consuming nothing — found by the first full-stack run
            # (F17, 2026-11-21: rag/iam consumers stopped for good after one KafkaTimeoutError).
            delay = max(self.retry_backoff_seconds, 0.5)
            while consumer is None and not self._stop.is_set():
                try:
                    consumer = self._make_consumer()
                except Exception as exc:  # noqa: BLE001 — retried with backoff, logged + metric
                    KAFKA_CONSUMER_CONNECTED.labels(topic=self.topic).set(0)
                    logger.error("tenant_consumer_init_error", topic=self.topic, error_type=type(exc).__name__,
                                 retry_in_s=round(delay, 1))
                    self._stop.wait(delay)
                    delay = min(delay * 2, 30.0)
            if consumer is None:
                return
            KAFKA_CONSUMER_CONNECTED.labels(topic=self.topic).set(1)
            logger.info("tenant_consumer_started", topic=self.topic, group_id=self.group_id)
            while not self._stop.is_set():
                try:
                    self.run_once(consumer, loop)
                except Exception as exc:  # noqa: BLE001 — keep the loop alive on broker errors
                    logger.error("tenant_consumer_poll_error", topic=self.topic, error_type=type(exc).__name__)
                    time.sleep(self.retry_backoff_seconds)
        except Exception as exc:  # noqa: BLE001
            logger.error("tenant_consumer_failed", topic=self.topic, error_type=type(exc).__name__)
        finally:
            KAFKA_CONSUMER_CONNECTED.labels(topic=self.topic).set(0)
            if consumer is not None:
                consumer.close()
            if self.cleanup is not None:
                try:
                    loop.run_until_complete(self.cleanup())
                except Exception as exc:  # noqa: BLE001 - shutting down; never mask the stop
                    logger.warning("tenant_consumer_cleanup_failed", error_type=type(exc).__name__)
            if own_engine is not None:
                try:
                    loop.run_until_complete(own_engine.dispose())
                except Exception as exc:  # noqa: BLE001 - shutting down; never mask the stop
                    logger.warning("tenant_consumer_engine_dispose_failed", error_type=type(exc).__name__)
                self.session_factory = configured
            loop.close()
            logger.info("tenant_consumer_stopped", topic=self.topic)

    def start(self) -> threading.Thread:
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name=f"consumer-{self.group_id}", daemon=True)
        self._thread.start()
        return self._thread

    def stop(self, timeout: float = 10.0) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=timeout)
