"""Trace export only when a collector exists (F17 finding 2026-11-21: endless export-retry log floods)."""

from opentelemetry.sdk.trace.export import BatchSpanProcessor

from shared.utils import tracing


def _processors():
    return list(tracing._provider._active_span_processor._span_processors)


def test_no_exporter_when_the_collector_does_not_resolve(monkeypatch):
    monkeypatch.delenv("OTEL_SDK_DISABLED", raising=False)
    monkeypatch.setenv("OTEL_ENABLED", "true")
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://no-such-collector.invalid:4317")
    tracing.setup_tracing("test-svc")
    assert _processors() == []


def test_explicitly_disabled_means_no_exporter(monkeypatch):
    monkeypatch.setenv("OTEL_ENABLED", "false")
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:4317")
    tracing.setup_tracing("test-svc")
    assert _processors() == []


def test_exporter_added_when_the_collector_resolves(monkeypatch):
    monkeypatch.delenv("OTEL_SDK_DISABLED", raising=False)
    monkeypatch.setenv("OTEL_ENABLED", "true")
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:4317")     # resolves; nothing is sent here
    tracing.setup_tracing("test-svc")
    assert any(isinstance(p, BatchSpanProcessor) for p in _processors())
    tracing._provider.shutdown()
