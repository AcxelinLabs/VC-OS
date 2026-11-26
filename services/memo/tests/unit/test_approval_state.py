"""F07-NR-01/03/05/06/10: memo approval state machine (pure)."""

from types import SimpleNamespace

import pytest

from app.core import approval_state as s


def _memo(**over):
    base = dict(status="draft", current_version=2, submitted_version=None, submitted_by=None, submitted_at=None,
                approved_version=None, approved_by=None, approved_at=None, last_decision=None,
                last_decision_by=None, last_decision_at=None, last_decision_reason=None)
    return SimpleNamespace(**{**base, **over})


def test_submit_moves_a_draft_to_pending_with_its_version():
    m = _memo()
    s.submit(m, user_sub="analyst-1")
    assert (m.status, m.submitted_version, m.submitted_by) == ("pending_approval", 2, "analyst-1")
    assert m.submitted_at is not None


@pytest.mark.parametrize("status", ["pending_approval", "approved"])
def test_only_drafts_can_be_submitted_or_edited(status):
    m = _memo(status=status)
    with pytest.raises(s.TransitionError):
        s.submit(m, user_sub="u")
    with pytest.raises(s.TransitionError):
        s.assert_editable(m)
    assert m.status == status


def test_approval_records_version_approver_and_time():
    m = _memo(status="pending_approval", submitted_version=2)
    out = s.apply_decision(m, decision="approved", version=2, decided_by="partner-1", reason="fine")
    assert out == s.DecisionOutcome(True, transition="approved")
    assert (m.status, m.approved_version, m.approved_by, m.last_decision) == ("approved", 2, "partner-1", "approved")
    assert m.approved_at is not None and m.last_decision_reason is None


@pytest.mark.parametrize("decision", ["rejected", "revision_requested"])
def test_rejection_returns_to_draft_with_the_reason(decision):
    m = _memo(status="pending_approval", submitted_version=2)
    out = s.apply_decision(m, decision=decision, version=2, decided_by="partner-1", reason="  Needs market data  ")
    assert out.applied and out.transition == decision
    assert (m.status, m.last_decision_reason, m.approved_version) == ("draft", "Needs market data", None)


@pytest.mark.parametrize("memo, decision, version, reason", [
    (_memo(status="draft"), "approved", 2, "not_pending"),                                 # redelivered / stale
    (_memo(status="approved", submitted_version=2, approved_version=2), "rejected", 2, "not_pending"),
    (_memo(status="pending_approval", submitted_version=2), "approved", 1, "version_mismatch"),
    (_memo(status="pending_approval", submitted_version=2), "approved", None, "version_mismatch"),
    (_memo(status="pending_approval", submitted_version=2), "expired", 2, "unknown_decision"),
])
def test_decisions_that_do_not_match_are_ignored(memo, decision, version, reason):
    before = dict(vars(memo))
    out = s.apply_decision(memo, decision=decision, version=version, decided_by="p", reason=None)
    assert out == s.DecisionOutcome(False, ignored_reason=reason)
    assert vars(memo) == before                                                             # unchanged


def test_new_draft_only_from_approved_and_keeps_the_approved_version():
    m = _memo(status="approved", current_version=3, approved_version=3)
    assert s.start_new_draft(m) == 4
    assert (m.status, m.current_version, m.approved_version) == ("draft", 4, 3)
    with pytest.raises(s.TransitionError):
        s.start_new_draft(m)
