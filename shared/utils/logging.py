import logging
import os

import structlog


def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    """Return a structured logger bound to the given name.

    The name is bound as the ``logger`` field. (It used to be added by
    ``structlog.stdlib.add_logger_name``, which needs a stdlib logger; with
    ``PrintLoggerFactory`` that raised ``AttributeError: 'PrintLogger' object has
    no attribute 'name'`` on every call at INFO or above — fixed 2026-11-15, SYS-T16.)
    """
    _configure_once()
    return structlog.get_logger().bind(logger=name)


_configured = False


def _configure_once() -> None:
    global _configured
    if _configured:
        return
    _configured = True

    log_level = os.getenv("LOG_LEVEL", "INFO").upper()
    is_dev = os.getenv("ENV", "development") == "development"

    shared_processors = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
    ]

    if is_dev:
        renderer = structlog.dev.ConsoleRenderer()
    else:
        renderer = structlog.processors.JSONRenderer()

    structlog.configure(
        processors=shared_processors + [renderer],
        wrapper_class=structlog.make_filtering_bound_logger(
            getattr(logging, log_level, logging.INFO)
        ),
        context_class=dict,
        # No explicit file: PrintLogger then uses the *current* sys.stdout each time,
        # instead of a stream object captured once at configuration (which can be closed).
        logger_factory=structlog.PrintLoggerFactory(),
    )
