import os
import socket
from urllib.parse import urlparse

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

_provider: TracerProvider | None = None


def _collector_resolves(endpoint: str) -> bool:
    host = urlparse(endpoint if "://" in endpoint else f"//{endpoint}").hostname
    if not host:
        return False
    try:
        socket.getaddrinfo(host, None)
        return True
    except OSError:
        return False


def setup_tracing(service_name: str) -> None:
    """Configure OTel tracing. Call once at service startup.

    Spans are always created (code may rely on them); they are EXPORTED only when tracing is not
    disabled (``OTEL_ENABLED=false`` / ``OTEL_SDK_DISABLED=true``) and the collector's host resolves.
    Without the optional observability profile there is no collector: every service used to retry the
    export forever and flood its log (found by the first full-stack run, F17, 2026-11-21). Now one
    line says export is off; start the collector and restart the service to export.
    """
    global _provider
    from shared.utils.logging import get_logger

    logger = get_logger(__name__)
    resource = Resource.create({"service.name": service_name})
    _provider = TracerProvider(resource=resource)
    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://otel-collector:4317")
    disabled = (os.getenv("OTEL_ENABLED", "true").lower() == "false"
                or os.getenv("OTEL_SDK_DISABLED", "false").lower() == "true")
    if disabled:
        logger.info("tracing_export_disabled", reason="disabled_by_config")
    elif not _collector_resolves(endpoint):
        logger.warning("tracing_export_disabled", reason="collector_not_resolvable", endpoint=endpoint)
    else:
        _provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint, insecure=True)))
        logger.info("tracing_export_enabled", endpoint=endpoint)
    trace.set_tracer_provider(_provider)


def get_tracer(name: str) -> trace.Tracer:
    return trace.get_tracer(name)
