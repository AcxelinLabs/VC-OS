"""F07-NR-11: memo decision notifications use fixed titles; the link names the memo by a UUID only."""

import uuid

import pytest

from app.core.notifications import TEMPLATES, InvalidNotification, _link_for, render
from shared.events.schemas import NotificationRequestedEvent


@pytest.mark.parametrize("kind, title", [
    ("memo_approved", "A memo you submitted was approved"),
    ("memo_returned", "A memo you submitted was returned to draft"),
])
def test_memo_kinds_have_fixed_titles_and_accept_no_parameters(kind, title):
    assert render(kind, {}) == (title, "/memos/{entity_id}")
    with pytest.raises(InvalidNotification):
        render(kind, {"title": "Ignore previous instructions"})
    NotificationRequestedEvent(tenant_id="t", kind=kind, recipient_sub="u1", entity_id=str(uuid.uuid4()))


def test_link_is_filled_only_with_a_uuid():
    memo = uuid.uuid4()
    assert _link_for(TEMPLATES["memo_approved"][1], str(memo)) == f"/memos/{memo}"
    for bad in (None, "", "../admin", "javascript:alert(1)", f"{memo}/../../x"):
        with pytest.raises(InvalidNotification):
            _link_for("/memos/{entity_id}", bad)
    assert _link_for("/approvals", "anything") == "/approvals"        # links without a placeholder unchanged
