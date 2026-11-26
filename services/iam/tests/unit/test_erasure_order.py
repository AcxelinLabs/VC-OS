"""F01-T11: FK-safe deletion order and report status rules (no external stores)."""

import pytest

from app.core.erasure import ErasureReport, deletion_order, tenant_hash


def test_children_are_deleted_before_parents():
    edges = [("score_results", "startups"), ("score_results", "scorecard_templates"),
             ("memo_versions", "memos"), ("canonical_entities", "canonical_entities")]
    order = deletion_order(["startups", "scorecard_templates", "score_results", "memos", "memo_versions",
                            "canonical_entities"], edges)
    assert order.index("score_results") < order.index("startups")
    assert order.index("score_results") < order.index("scorecard_templates")
    assert order.index("memo_versions") < order.index("memos")
    assert len(order) == 6  # self-reference does not block


def test_cycle_is_reported():
    with pytest.raises(RuntimeError, match="cycle"):
        deletion_order(["a", "b"], [("a", "b"), ("b", "a")])


def test_tenant_hash_is_stable_and_not_the_id():
    assert tenant_hash("startup-sandbox:1") == tenant_hash("startup-sandbox:1")
    assert "startup" not in tenant_hash("startup-sandbox:1") and len(tenant_hash("x")) == 16


@pytest.mark.parametrize("states, dry_run, status", [
    ({"a": "erased", "b": "erased"}, False, "completed"),
    ({"a": "erased", "b": "not_configured"}, False, "incomplete"),
    ({"a": "erased", "b": "failed"}, False, "failed"),
    ({"a": "would_erase"}, True, "dry_run"),
])
def test_status_is_completed_only_when_every_store_was_erased(states, dry_run, status):
    report = ErasureReport(erasure_id="e", tenant_ref="r", dry_run=dry_run,
                           stores={k: {"state": v} for k, v in states.items()})
    assert report.finalise().status == status
