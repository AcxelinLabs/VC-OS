"""Content-free guard audit records (specs F02-NR-12, rule F02-R-07).

One record per guarded call: who, what purpose, which model tier, the decision and reason
codes with counts. Never prompt, document or response text. Default sink: the structured
logger ``vcos.guard.audit`` (shipped with the service logs / OTel); tests and other sinks
plug in via :func:`set_audit_sink`.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

_log = logging.getLogger("vcos.guard.audit")
AuditSink = Callable[[dict[str, Any]], None]


def _log_sink(record: dict[str, Any]) -> None:
    _log.info(json.dumps(record, sort_keys=True))


_sink: AuditSink = _log_sink


def set_audit_sink(sink: AuditSink | None) -> None:
    global _sink
    _sink = sink or _log_sink


def _metrics(ctx, operation: str, model: str, decision: str, findings: list, review_required: bool,
             retries: int, seconds: float | None) -> None:
    from shared.observability import metrics as m

    m.GUARD_CALLS_TOTAL.labels(purpose=ctx.purpose, operation=operation, decision=decision).inc()
    for f in findings:
        m.GUARD_FINDINGS_TOTAL.labels(purpose=ctx.purpose, guard=f.guard, code=f.code).inc(f.count)
    if review_required:
        m.GUARD_REVIEW_REQUIRED_TOTAL.labels(purpose=ctx.purpose).inc()
    if retries:
        m.GUARD_OUTPUT_RETRIES_TOTAL.labels(purpose=ctx.purpose).inc(retries)
    if seconds is not None:
        m.LLM_CALL_SECONDS.labels(purpose=ctx.purpose, operation=operation, model=model).observe(seconds)


def emit(*, ctx, operation: str, task_type: str, model: str, decision: str,
         findings: list, review_required: bool, retries: int = 0, items: int = 0,
         seconds: float | None = None, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    _metrics(ctx, operation, model, decision, findings, review_required, retries, seconds)
    record = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "tenant": ctx.tenant_id,
        "user": ctx.user_sub,
        "purpose": ctx.purpose,
        "workflow_id": ctx.workflow_id,
        "operation": operation,          # complete | embed
        "task_type": task_type,
        "model": model,
        "decision": decision,            # allowed | flagged | blocked | denied | failed
        "codes": {f"{f.guard}:{f.code}": f.count for f in findings},
        "review_required": review_required,
        "retries": retries,
        "untrusted_items": items,
        "seconds": round(seconds, 3) if seconds is not None else None,
        # F19: routing rule, policy version, data class, escalation, tokens, cost — no content
        **(extra or {}),
    }
    _sink(record)
    return record
