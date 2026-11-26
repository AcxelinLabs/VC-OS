"""PeerComparator (F02-T04). Live comparison uses the real router (ANALYSIS → Claude)."""
from __future__ import annotations

import pytest

from app.core.peer_comparator import PeerComparator
from shared.llm.guard import GuardOutputInvalid
from shared.testing_guard import make_guard
from shared.testing_live import live_guard, require_live


@pytest.fixture
def comparator() -> PeerComparator:
    return PeerComparator()


def _make_companies(sector: str, stage: str, count: int) -> list[dict]:
    return [{"name": f"Company-{i}", "sector": sector, "stage": stage, "funding": i * 1_000_000}
            for i in range(1, count + 1)]


def test_find_peers_filters_by_sector_and_stage(comparator):
    companies = [
        {"name": "Match1", "sector": "fintech", "stage": "seed"},
        {"name": "Match2", "sector": "Fintech", "stage": "Seed"},
        {"name": "WrongSector", "sector": "healthtech", "stage": "seed"},
        {"name": "WrongStage", "sector": "fintech", "stage": "series-a"},
    ]
    names = [c["name"] for c in comparator.find_peers("fintech", "seed", companies)]
    assert names == ["Match1", "Match2"]


def test_find_peers_returns_max_5(comparator):
    assert len(comparator.find_peers("fintech", "seed", _make_companies("fintech", "seed", 10))) == 5


def test_find_peers_empty_when_no_match(comparator):
    assert comparator.find_peers("fintech", "seed", _make_companies("healthtech", "series-b", 5)) == []


def test_no_peers_is_answered_by_rule_without_a_call(comparator):
    guard, router = make_guard()
    assert comparator.compare_to_peers({"name": "X"}, [], guard)["relative_positioning"] == "inline"
    assert router.calls == []


def test_compare_to_peers_live(comparator):
    from shared.testing_live import require_paid_api
    require_paid_api("anthropic")   # paid API: paused until deployment when VCOS_PAID_API_PAUSED=1
    require_live("ANTHROPIC_API_KEY")
    startup = {"name": "LedgerLite", "sector": "fintech", "stage": "seed", "arr_usd": 1_200_000,
               "growth_yoy": "3x", "customers": 400}
    peers = [{"name": "BookKeepCo", "sector": "fintech", "stage": "seed", "arr_usd": 300_000, "customers": 90},
             {"name": "TallyNow", "sector": "fintech", "stage": "seed", "arr_usd": 500_000, "customers": 150}]
    result = comparator.compare_to_peers(startup, peers, live_guard(purpose="test"))
    assert result["relative_positioning"] in {"ahead", "inline", "behind"}
    assert result["comparison_summary"].strip()
    assert isinstance(result["key_differentiators"], list)


def test_failure_path_invalid_positioning_twice_raises(comparator):
    """Scripted failure path only."""
    bad = '{"comparison_summary": "x", "relative_positioning": "sideways", "key_differentiators": []}'
    guard, _ = make_guard(bad, bad)
    with pytest.raises(GuardOutputInvalid):
        comparator.compare_to_peers({"name": "X"}, [{"name": "P"}], guard)
