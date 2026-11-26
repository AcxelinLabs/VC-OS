"""Cross-tenant leakage checks on model context and output (specs F02-NR-08, NR-09, T08).

- Other tenants' identifiers: any ``startup-sandbox:<id>`` that is not the caller's own
  tenant appearing in output is flagged and masked.
- Canaries: in test/staging, synthetic per-tenant canary strings are seeded into each
  tenant's data (``VCOS_GUARD_CANARIES`` = JSON ``{"tenant": ["canary", ...]}``). A canary of
  another tenant in a prompt means the context builder leaked → the call is BLOCKED; in an
  output → masked and flagged.
"""

from __future__ import annotations

import json
import os
import re

from shared.auth.jwt_policy import SANDBOX_PREFIX

_SANDBOX_ID = re.compile(re.escape(SANDBOX_PREFIX) + r"[A-Za-z0-9._:-]+")


def canaries() -> dict[str, list[str]]:
    raw = os.getenv("VCOS_GUARD_CANARIES", "")
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return {str(t): [str(c) for c in cs if c] for t, cs in data.items() if isinstance(cs, list)}


def foreign_canaries(text: str, tenant_id: str) -> int:
    return sum(text.count(c) for t, cs in canaries().items() if t != tenant_id for c in cs)


def scan_output(text: str, tenant_id: str) -> tuple[str, dict[str, int]]:
    """Mask other tenants' identifiers and canaries in model output; return counts."""
    counts: dict[str, int] = {}

    def _mask_id(m: re.Match) -> str:
        if m.group(0) == tenant_id:
            return m.group(0)
        counts["foreign_tenant_id"] = counts.get("foreign_tenant_id", 0) + 1
        return "[REDACTED-TENANT]"

    text = _SANDBOX_ID.sub(_mask_id, text)
    for t, cs in canaries().items():
        if t == tenant_id:
            continue
        for c in cs:
            n = text.count(c)
            if n:
                counts["foreign_canary"] = counts.get("foreign_canary", 0) + n
                text = text.replace(c, "[REDACTED-CANARY]")
    return text, counts
