"""Memo approval lifecycle (specs F07-NR-01, NR-03…06, NR-10). Pure state changes, no I/O.

    draft ──submit──► pending_approval ──approved──► approved ──new draft──► draft (version + 1)
                             └──rejected / revision_requested──► draft (with the reviewer's reason)

Decisions are made by people in the approval service (F07-R-01); this module only applies a
decision that names the version that was submitted. No model output ever reaches these functions
(F07-R-02).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

DRAFT, PENDING, APPROVED = "draft", "pending_approval", "approved"
STATES = (DRAFT, PENDING, APPROVED)
_RETURN_DECISIONS = {"rejected", "revision_requested"}


class TransitionError(Exception):
    """The requested change is not allowed in the memo's current state (HTTP 409)."""


@dataclass(frozen=True)
class DecisionOutcome:
    applied: bool
    transition: str | None = None       # approved | rejected | revision_requested
    ignored_reason: str | None = None   # not_pending | version_mismatch | unknown_decision


def _now() -> datetime:
    return datetime.now(timezone.utc)


def submit(memo, *, user_sub: str, now: datetime | None = None) -> None:
    if getattr(memo, "kind", "investment") == "improvement":
        # F05 / principle 6: founder feedback stays in the founder's workspace; there is no VC approval
        raise TransitionError("Founder feedback memos are not submitted for approval; they stay in your workspace.")
    if memo.status != DRAFT:
        raise TransitionError(f"Only a draft memo can be submitted; this memo is '{memo.status}'.")
    memo.status = PENDING
    memo.submitted_version = memo.current_version
    memo.submitted_by = user_sub
    memo.submitted_at = now or _now()


def assert_editable(memo) -> None:
    if memo.status == PENDING:
        raise TransitionError("This memo is waiting for approval and cannot be edited.")
    if memo.status == APPROVED:
        raise TransitionError("An approved memo cannot be edited. Start a new draft to make changes.")


def apply_decision(memo, *, decision: str, version: int | None, decided_by: str, reason: str | None,
                   now: datetime | None = None) -> DecisionOutcome:
    if decision not in {"approved"} | _RETURN_DECISIONS:
        return DecisionOutcome(False, ignored_reason="unknown_decision")
    if memo.status != PENDING:
        return DecisionOutcome(False, ignored_reason="not_pending")
    if version is None or version != memo.submitted_version or version != memo.current_version:
        return DecisionOutcome(False, ignored_reason="version_mismatch")
    when = now or _now()
    memo.last_decision, memo.last_decision_by, memo.last_decision_at = decision, decided_by, when
    if decision == "approved":
        memo.status = APPROVED
        memo.approved_version, memo.approved_by, memo.approved_at = version, decided_by, when
        memo.last_decision_reason = None
    else:
        memo.status = DRAFT
        memo.last_decision_reason = (reason or "").strip()[:2000] or None
    return DecisionOutcome(True, transition=decision)


def start_new_draft(memo) -> int:
    """Approved memo → draft with the next version number; the approved version stays recorded."""
    if memo.status != APPROVED:
        raise TransitionError(f"Only an approved memo needs a new draft; this memo is '{memo.status}'.")
    memo.status = DRAFT
    memo.current_version += 1
    return memo.current_version
