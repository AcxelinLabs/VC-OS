"""ExplanationService through the real AI guard (F02-T04/T07).

LIVE: real Claude (SCORING tier). Scripted router only for the invalid-output failure path.
"""

import json

import pytest

from app.core.explanation_service import ExplanationService
from shared.llm.guard import GuardOutputInvalid
from shared.testing_guard import make_guard
from shared.testing_live import live_guard, require_live

SCORES = {"traction": 13.0, "founder_quality": 17.0, "defensibility": 3.0}
SIGNALS = {"traction": ["ARR grew from $1.4M to $4.2M in 2024 with 128% net revenue retention."],
           "founder_quality": ["The CEO previously founded and sold a logistics-software company."],
           "defensibility": ["No patents; the product could be copied by competitors in months."]}


def test_live_explanation_is_grounded_in_scores_and_evidence():
    from shared.testing_live import require_paid_api
    require_paid_api("anthropic")   # paid API: paused until deployment when VCOS_PAID_API_PAUSED=1
    require_live("ANTHROPIC_API_KEY")
    strengths, weaknesses, recommendation, text = ExplanationService().generate_explanation(
        "Acme Robotics", SCORES, 66.0, SIGNALS, live_guard(purpose="screening"))
    assert recommendation in {"advance", "watch", "pass"} and text.strip()
    assert strengths and weaknesses
    assert any("defens" in w.lower() or "patent" in w.lower() or "cop" in w.lower() for w in weaknesses)


def test_names_and_evidence_are_untrusted_scores_are_trusted_instructions():
    reply = json.dumps({"strengths": ["s"], "weaknesses": ["w"], "recommendation": "watch", "explanation": "e"})
    guard, router = make_guard(reply)
    ExplanationService().generate_explanation("Acme Robotics", SCORES, 66.0, SIGNALS, guard)
    prompt = router.calls[0]["prompt"]
    assert '"traction": 13.0' in prompt.split("<untrusted_document")[0]          # scores before any data block
    assert 'source="record"' in prompt and prompt.count('source="document"') == 3
    assert "Acme Robotics" not in router.calls[0]["system"]


def test_failure_path_invalid_output_twice_raises_no_invented_recommendation():
    guard, router = make_guard('{"recommendation": "strong buy"}', "not json")
    with pytest.raises(GuardOutputInvalid):
        ExplanationService().generate_explanation("Acme", SCORES, 66.0, SIGNALS, guard)
    assert len(router.calls) == 2
