"""Unit tests for the LLM router task-type dispatch logic."""
from unittest.mock import MagicMock, patch

import pytest

from types import SimpleNamespace

from shared.llm.client import LLMRouter, ModelResponseError, TaskType, claude_text
from shared.testing_live import require_live


def _msg(text, stop="end_turn", thinking=False):
    blocks = [SimpleNamespace(type="thinking", thinking="")] if thinking else []
    blocks += [SimpleNamespace(type="text", text=text)] if text is not None else []
    return SimpleNamespace(content=blocks, stop_reason=stop)


@pytest.fixture()
def router(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    with (
        patch("shared.llm.client.anthropic.Anthropic") as mock_anthropic,
        patch("shared.llm.client.httpx.post") as mock_post,
    ):
        mock_anthropic.return_value = MagicMock()
        # json must be a MagicMock (not a lambda) so tests can override json.return_value.
        mock_post.return_value = MagicMock(json=MagicMock(return_value={"response": "ollama-result"}))
        yield LLMRouter(), mock_anthropic.return_value, mock_post


def test_extraction_routes_to_ollama(router):
    r, _claude, mock_post = router
    mock_post.return_value.json.return_value = {"response": "extracted"}
    mock_post.return_value.raise_for_status = lambda: None
    result = r.complete(TaskType.EXTRACTION, "extract this")
    assert mock_post.called
    assert result == "extracted"


def test_classification_routes_to_ollama(router):
    r, _claude, mock_post = router
    mock_post.return_value.json.return_value = {"response": "classified"}
    mock_post.return_value.raise_for_status = lambda: None
    result = r.complete(TaskType.CLASSIFICATION, "classify this")
    assert mock_post.called
    assert result == "classified"


def test_analysis_routes_to_the_cheapest_model_measured_at_the_floor(router):
    """F19-NR-15: compliance measured 1.0 for sonnet-4-6 and sonnet-5-5 (evals/model_quality); the
    cheaper one (catalog prices) serves ANALYSIS."""
    r, mock_claude, _post = router
    mock_claude.messages.create.return_value = _msg("analysis result")
    result = r.complete(TaskType.ANALYSIS, "analyse this")
    call_kwargs = mock_claude.messages.create.call_args[1]
    assert call_kwargs["model"] == "claude-sonnet-5-5"
    assert result == "analysis result"


def test_unmeasured_ic_memo_keeps_its_previous_model_provisionally(router):
    """No IC-memo measurement yet: the class order (previous routing first) is kept, marked provisional."""
    r, mock_claude, _post = router
    mock_claude.messages.create.return_value = _msg("ic memo")
    result = r.complete(TaskType.IC_MEMO, "write IC memo")
    assert result == "ic memo"
    call_kwargs = mock_claude.messages.create.call_args[1]
    assert call_kwargs["model"] == "claude-opus-4-6"


def test_system_prompt_passed_to_claude_as_a_cached_block(router):
    """F19-NR-18: the stable system prompt is marked for prompt caching."""
    r, mock_claude, _post = router
    mock_claude.messages.create.return_value = _msg("result")
    r.complete(TaskType.SCORING, "score this", system="You are a scoring expert.")
    call_kwargs = mock_claude.messages.create.call_args[1]
    assert call_kwargs["system"] == [{"type": "text", "text": "You are a scoring expert.",
                                      "cache_control": {"type": "ephemeral"}}]


def test_system_prompt_passed_to_ollama(router):
    r, _claude, mock_post = router
    mock_post.return_value.json.return_value = {"response": "ok"}
    mock_post.return_value.raise_for_status = lambda: None
    r.complete(TaskType.EXTRACTION, "extract", system="You are an extractor.")
    payload = mock_post.call_args[1]["json"]
    assert payload["system"] == "You are an extractor."


# ---- claude_text (fixed 2026-11-18: content[0] was a ThinkingBlock on claude-haiku-5-5) ----

def test_text_after_a_thinking_block_is_returned():
    assert claude_text(_msg('{"a": 1}', thinking=True)) == '{"a": 1}'


def test_multiple_text_blocks_are_joined():
    msg = SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text="ab"),
                                                           SimpleNamespace(type="text", text="cd")])
    assert claude_text(msg) == "abcd"


@pytest.mark.parametrize("msg,reason", [
    (_msg("partial", stop="max_tokens"), "max_tokens"),
    (_msg(None, stop="refusal"), "refusal"),
    (_msg(None, thinking=True), "no_text"),
])
def test_unusable_replies_raise_with_a_reason_code(msg, reason):
    with pytest.raises(ModelResponseError) as err:
        claude_text(msg)
    assert err.value.reason == reason


def test_live_cheap_claude_tier_returns_text():
    """REAL call on the model that failed (thinking on by default)."""
    from shared.testing_live import require_paid_api
    require_paid_api("anthropic")   # paid API: paused until deployment when VCOS_PAID_API_PAUSED=1
    require_live("ANTHROPIC_API_KEY")
    out = LLMRouter().complete(TaskType.EXTRACTION_PRECISE, 'Reply with exactly: {"ok": true}', max_tokens=2000)
    assert '"ok"' in out

@pytest.mark.parametrize("model,expected", [("claude-haiku-5-5", 2048), ("claude-sonnet-5-5", 2048),
                                            ("claude-sonnet-4-6", 16), ("claude-opus-4-6", 16)])
def test_small_budgets_leave_room_for_thinking_on_5_family(router, model, expected):
    r, mock_claude, _post = router
    mock_claude.messages.create.return_value = _msg("7")
    r._claude_complete(model, "score", None, 16)
    assert mock_claude.messages.create.call_args[1]["max_tokens"] == expected


def test_live_tiny_budget_on_thinking_model_still_answers():
    """REAL call: the 16-token score request that failed 9/9 on claude-haiku-5-5."""
    from shared.testing_live import require_paid_api
    require_paid_api("anthropic")   # paid API: paused until deployment when VCOS_PAID_API_PAUSED=1
    require_live("ANTHROPIC_API_KEY")
    assert LLMRouter()._claude_complete("claude-haiku-5-5", "Reply with only the number 7.", None, 16).strip() == "7"


def test_router_imports_without_a_key_and_a_claude_call_says_what_is_missing(monkeypatch):
    """The client is created lazily (2026-11-19): services that only import shared.llm start
    without ANTHROPIC_API_KEY; the first Claude call names the missing key."""
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    r = LLMRouter()
    with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY"):
        r._claude_complete("claude-sonnet-4-6", "x", None, 10)


def test_fact_verifiers_route_to_two_different_measured_models():
    """F02-T09 two-model agreement: the measurement-chosen models differ (catalog quality + prices)."""
    first = LLMRouter().model_for(TaskType.FACT_VERIFICATION)
    second = LLMRouter().model_for(TaskType.FACT_VERIFICATION_SECOND)
    assert first == "anthropic:claude-sonnet-5-5"
    assert second == "anthropic:claude-haiku-5-5"
    assert first != second
    assert LLMRouter().model_for(TaskType.EXTRACTION_PRECISE) == "anthropic:claude-haiku-5-5"
