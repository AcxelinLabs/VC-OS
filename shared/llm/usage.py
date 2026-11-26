"""Per-call usage records → per-tenant cost (specs F19-NR-19, NR-20).

``record_llm`` / ``record_tool`` build a content-free ``UsageRecordedEvent`` (tenant, purpose, task
type, model, tokens, cost — never prompt, response or document text) and hand it to the sink. The
default sink publishes to Kafka (``vc.llm.usage``) from a background thread, so a model call never
waits on the broker; the eval service stores the records and builds the weekly reports. A failed
publish is logged and counted (alert ``VcosUsageRecordsDropped``) — cost reports must not silently
miss calls.
"""

from __future__ import annotations

import queue
import threading
from collections.abc import Callable

from shared.events.schemas import UsageRecordedEvent
from shared.utils.logging import get_logger

logger = get_logger(__name__)
UsageSink = Callable[[UsageRecordedEvent], None]


class _KafkaUsagePublisher:
    """Bounded queue + daemon thread; never blocks the caller."""

    def __init__(self, maxsize: int = 10_000) -> None:
        self._queue: queue.Queue[UsageRecordedEvent] = queue.Queue(maxsize=maxsize)
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    def __call__(self, event: UsageRecordedEvent) -> None:
        from shared.observability.metrics import USAGE_RECORDS_DROPPED_TOTAL

        self._ensure_thread()
        try:
            self._queue.put_nowait(event)
        except queue.Full:
            USAGE_RECORDS_DROPPED_TOTAL.labels(reason="queue_full").inc()
            logger.error("usage_record_dropped", reason="queue_full", kind=event.kind)

    def _ensure_thread(self) -> None:
        with self._lock:
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._run, name="usage-publisher", daemon=True)
                self._thread.start()

    def _run(self) -> None:
        from shared.events.producer import kafka_producer
        from shared.events.topics import KafkaTopic
        from shared.observability.metrics import USAGE_RECORDS_DROPPED_TOTAL, USAGE_RECORDS_PUBLISHED_TOTAL

        while True:
            event = self._queue.get()
            try:
                kafka_producer.publish(KafkaTopic.LLM_USAGE, event, event.tenant_id)
                USAGE_RECORDS_PUBLISHED_TOTAL.labels(kind=event.kind).inc()
            except Exception as exc:  # noqa: BLE001 — counted + alerted; the model call already succeeded
                USAGE_RECORDS_DROPPED_TOTAL.labels(reason="publish_failed").inc()
                logger.error("usage_record_dropped", reason="publish_failed", error_type=type(exc).__name__)
            finally:
                self._queue.task_done()

    def flush(self, timeout: float = 10.0) -> bool:
        """Wait until queued records were handed to Kafka (tests, shutdown)."""
        done = threading.Event()

        def _wait():
            self._queue.join()
            done.set()

        threading.Thread(target=_wait, daemon=True).start()
        return done.wait(timeout)


_publisher = _KafkaUsagePublisher()
_sink: UsageSink = _publisher


def set_usage_sink(sink: UsageSink | None) -> None:
    global _sink
    _sink = sink or _publisher


def flush(timeout: float = 10.0) -> bool:
    return _publisher.flush(timeout)


def _emit(event: UsageRecordedEvent) -> None:
    try:
        _sink(event)
    except Exception as exc:  # noqa: BLE001 — usage accounting never breaks the caller
        from shared.observability.metrics import USAGE_RECORDS_DROPPED_TOTAL

        USAGE_RECORDS_DROPPED_TOTAL.labels(reason="sink_error").inc()
        logger.error("usage_record_dropped", reason="sink_error", error_type=type(exc).__name__)


def record_llm(*, ctx, task_type: str, model_key: str, usage, cost_usd: float, decision: str,
               escalated: bool = False, provisional: bool = False, policy_version: str | None = None) -> None:
    from shared.llm.catalog import catalog

    m = catalog().get(model_key)
    _emit(UsageRecordedEvent(
        tenant_id=ctx.tenant_id, kind="llm", purpose=ctx.purpose, task_type=task_type, model=model_key,
        provider=m.provider, hosting=m.hosting, input_tokens=usage.input_tokens, output_tokens=usage.output_tokens,
        cache_write_tokens=usage.cache_write_tokens, cache_read_tokens=usage.cache_read_tokens,
        cost_usd=round(cost_usd, 8), decision=decision, escalated=escalated, provisional=provisional,
        policy_version=policy_version, user_sub=ctx.user_sub, workflow_id=ctx.workflow_id))


def record_tool(*, tenant_id: str, purpose: str, tool_key: str, user_sub: str | None = None,
                workflow_id: str | None = None, calls: int = 1) -> float:
    """A paid tool call (e.g. one web search). Returns its cost in USD (0 when the price is unknown)."""
    from shared.llm.catalog import catalog
    from shared.observability.metrics import TOOL_COST_USD_TOTAL

    tool = catalog().tool(tool_key)
    cost = (tool.price_per_call or 0.0) * calls
    if cost:
        TOOL_COST_USD_TOTAL.labels(tool=tool_key).inc(cost)
    _emit(UsageRecordedEvent(
        tenant_id=tenant_id, kind="tool", purpose=purpose, task_type=tool.kind, model=tool_key,
        provider=tool.provider, hosting="api", calls=calls, cost_usd=round(cost, 8),
        user_sub=user_sub, workflow_id=workflow_id))
    return cost
