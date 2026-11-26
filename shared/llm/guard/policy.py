"""Per-purpose PII redaction policy (specs F02-NR-06).

What a task does not need is redacted before the provider sees it. Contact details
(email, phone, postal address) are never needed by any current VC-OS task. Person names
are kept where the task is about people (entity extraction, adverse-event screening,
team assessment); a name that appears as a *contact line* ("CEO: Jane Doe") is otherwise
redacted. C4 data (government ids, payment/bank numbers, PHI) is never sent at all —
that is a block, not a redaction (F02-NR-07).
"""

from __future__ import annotations

CONTACT = frozenset({"email", "phone", "address"})
CONTACT_AND_NAMES = CONTACT | {"contact_name"}

# purpose prefix → kinds to redact (most specific prefix wins)
_POLICY: dict[str, frozenset[str]] = {
    "entity.ner": CONTACT,                 # names are the point of NER
    "risk.adverse_events": CONTACT,        # screening needs the person's name
    "screening": CONTACT,                  # team signals mention founders by name
    "memo": CONTACT,
    "": CONTACT_AND_NAMES,                 # default
}


def redaction_for(purpose: str) -> frozenset[str]:
    best = ""
    for prefix in _POLICY:
        if prefix and (purpose == prefix or purpose.startswith(prefix + ".")) and len(prefix) > len(best):
            best = prefix
    return _POLICY[best]
