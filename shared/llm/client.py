import os
import re
from dataclasses import dataclass
from enum import Enum
from typing import Optional

import anthropic
import httpx


class TaskType(str, Enum):
    # Ollama (local) tasks — cheap, fast
    EXTRACTION = "extraction"
    CLASSIFICATION = "classification"
    SUMMARIZE_SHORT = "summarize_short"
    # Extraction where exact values matter (model chosen by the gateway from config/llm, F19).
    # Evidence (live, 2026-11-18, financial board-update fixture, 4 metrics must be exact):
    #   ollama:llama3.2         4/5 exact (missed headcount once), 11.8 s avg
    #   anthropic:haiku-5-5     5/5 exact, 0.9 s avg
    # Correction 2026-11-18: an earlier note claimed llama3.2 failed 2/2; part of that was a VC-OS
    # bug (the output schema was not stated in the prompt), fixed in shared/llm/guard/guarded.py.
    # Exact financials feed anomaly detection, so 80% is below the floor (R-LLM-04/05). Interim
    # until F19 measures per-model quality per task and selects automatically.
    # Entity NER (entity.ner) also routes here. Evidence: tools/eval/model_quality.py ner,
    # 4 labelled docs x 3 runs, floor = every required entity found in >= 95% of runs
    # (evals/model_quality/ner-2026-11-19.json):
    #   ollama:llama3.2         run 1: 91.7% (11/12), recall 0.94, ~30 s/doc;
    #                           run 2: 83.3% (10/12), recall 0.88, ~42 s/doc — below floor
    #   anthropic:haiku-5-5     100% (12/12), recall 1.00, ~1.8 s/doc (after the thinking-block
    #                           fix in claude_text; before it, 5/12 calls crashed)
    # (file date is UTC; the runs were on 2026-11-18 local time)
    # Screening dimension scores (screening.score) also route here: llama3.2 44%, haiku-5-5 100%
    # with 0% injection-induced score change (evals/model_quality/scoring-2026-11-19.json).
    EXTRACTION_PRECISE = "extraction_precise"
    # Claude Sonnet tasks — reasoning, analysis
    ANALYSIS = "analysis"
    MEMO_DRAFT = "memo_draft"
    RISK_REVIEW = "risk_review"
    SCORING = "scoring"
    # Claude Opus tasks — complex reasoning, final outputs
    COMPLEX_REASONING = "complex_reasoning"
    IC_MEMO = "ic_memo"
    # Fact verification (memo grounding, F02-T09): does the evidence state every fact in a claim?
    # Evidence (live, 2026-11-19, tools/eval/grounding_eval.py): on the golden set sonnet-4-6 and
    # sonnet-5-5 both scored 0 NR-05 violations / recall 1.0, but on live memo sections judged by
    # the other model, sonnet-4-6 cited claims with added qualifiers ("operates EXCLUSIVELY in ...",
    # a time attribution) despite explicit instructions; sonnet-5-5 rejected them. Routed by the
    # gateway (config/llm): the quality floor and measurements decide the model.
    FACT_VERIFICATION = "fact_verification"
    # Second, independent fact verifier: memo citations need BOTH verifiers to agree (owner decision
    # 2026-11-19, NR-05 kept at 0). Routed by the gateway (config/llm) from measurement
    # (tools/eval/grounding_eval.py; evidence recorded in tasks.md EVAL-F02-T09).
    # Measured 2026-11-19 with first = claude-sonnet-5-5: pair with claude-haiku-5-5 → golden set 0 NR-05
    # violations in 3/3 runs, mean recall 0.965 (evals/grounding/production-golden-2026-11-19.json);
    # live (2 runs, single opus-5-5 judge): 2 of 76 citations disputed, 2 of 171 claims unlabelled facts.
    # Haiku is the cheapest second model meeting the golden floor; other pairs not measured yet.
    FACT_VERIFICATION_SECOND = "fact_verification_second"
    # F05 founder improvement memo (startup workspaces only; routing rule startup-improvement-memo).
    # Quality floor and measurements in config/llm (tools/eval/model_quality.py improvement_memo).
    IMPROVEMENT_MEMO = "improvement_memo"


class ModelResponseError(Exception):
    """The provider answered, but not with a usable text reply (refusal, truncated, no text).
    ``reason`` is a code (stop reason), never content."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def claude_text(msg) -> str:
    """The text of a Claude Messages response.

    Fixed 2026-11-18: the old code returned ``msg.content[0].text``. Claude 5-family models
    (e.g. claude-haiku-5-5) think by default and put a ``thinking`` block FIRST, so that
    raised AttributeError on a live run (5 of 12 NER eval calls). Text blocks are joined;
    a refusal, a reply cut off by ``max_tokens`` or a reply without text raises.
    """
    stop = getattr(msg, "stop_reason", None)
    if stop in ("refusal", "max_tokens"):
        raise ModelResponseError(stop)
    text = "".join(block.text for block in msg.content if getattr(block, "type", None) == "text")
    if not text.strip():
        raise ModelResponseError("no_text")
    return text


_THINKS_BY_DEFAULT = re.compile(r"^claude-(haiku|sonnet|opus|fable|mythos)-5(\b|-)")
THINKING_MIN_TOKENS = 2048


def provider_errors() -> tuple[type[BaseException], ...]:
    """Exceptions meaning "this model/provider failed" — the gateway falls back on these only."""
    return (anthropic.APIError, httpx.HTTPError, TimeoutError, ConnectionError, ModelResponseError)


@dataclass(frozen=True)
class Usage:
    """Token counts of one provider call (F19-NR-19). No content."""
    input_tokens: int = 0
    output_tokens: int = 0
    cache_write_tokens: int = 0
    cache_read_tokens: int = 0

    def __add__(self, other: "Usage") -> "Usage":
        return Usage(self.input_tokens + other.input_tokens, self.output_tokens + other.output_tokens,
                     self.cache_write_tokens + other.cache_write_tokens,
                     self.cache_read_tokens + other.cache_read_tokens)


@dataclass(frozen=True)
class ProviderResult:
    text: str
    usage: Usage
    model_key: str


class LLMRouter:
    """Provider adapter: calls ONE catalog model (Anthropic SDK or local Ollama) and reports usage.

    Which model serves a task is decided by the model gateway (shared/llm/gateway.py) from
    config/llm/models.yaml + routing-policy.yaml (F19). Changed 2026-11-19: model ids were
    hard-coded here per task tier (and ``LLM_LOCAL_PROVIDER`` / ``ANTHROPIC_CHEAP_MODEL`` switched
    tiers); the catalog and policy now own that, including the C3 → self-hosted-only rule.
    ``model_for`` / ``complete`` remain for callers that pass a task type without a request
    context (the gateway's default context).
    """

    def __init__(self) -> None:
        # Created on first Claude call (changed 2026-11-19): the module-level singleton made every
        # service that merely imports shared.llm (e.g. ingestion, for the C4 detectors) require
        # ANTHROPIC_API_KEY at start-up. A missing key now fails the first Claude call instead.
        self._claude_client: anthropic.Anthropic | None = None
        self._claude_key: str | None = None
        self._ollama_base = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
        from shared.llm.catalog import catalog

        local = catalog().of_class("local-small")
        self._ollama_model = local[0].model if local else ""

    @property
    def _claude(self) -> anthropic.Anthropic:
        key = os.getenv("ANTHROPIC_API_KEY")
        if not key:
            raise RuntimeError("ANTHROPIC_API_KEY is not set — ask the owner for it (rule R-EV-07)")
        if self._claude_client is None or key != self._claude_key:
            # a rotated key in the environment is picked up without a code change (F19-NR-09)
            self._claude_client = anthropic.Anthropic(api_key=key)
            self._claude_key = key
        return self._claude_client

    # ------------------------------------------------------------------ catalog-model calls
    def call(self, model_key: str, prompt: str, system: Optional[str] = None, max_tokens: int = 4096,
             json_schema: Optional[dict] = None) -> ProviderResult:
        from shared.llm.catalog import catalog

        m = catalog().get(model_key)
        if m.provider == "ollama":
            text, usage = self._ollama_call(m.model, prompt, system, max_tokens, json_schema, think=m.ollama_think)
        else:
            text, usage = self._claude_call(m.model, prompt, system, max_tokens,
                                            cache_system="prompt_cache" in m.capabilities,
                                            thinks=m.thinks_by_default)
        return ProviderResult(text, usage, model_key)

    # ------------------------------------------------------------------ task-type API (default context)
    def model_for(self, task_type: TaskType) -> str:
        """The model the gateway would pick for ``task_type`` in the default context, "<provider>:<model>"."""
        from shared.llm.gateway import default_chain

        return default_chain(str(getattr(task_type, "value", task_type)))[0]

    def complete(self, task_type: TaskType, prompt: str, system: Optional[str] = None, max_tokens: int = 4096,
                 json_schema: Optional[dict] = None) -> str:
        """``json_schema`` (optional): the JSON schema the caller will validate against. Local
        models get it as Ollama structured-output ``format`` (generation constrained to the
        schema — added 2026-11-18 after llama3.2 produced invalid JSON on live web content);
        Claude follows the schema stated in the instructions."""
        return self.call(self.model_for(task_type), prompt, system, max_tokens, json_schema).text

    # ------------------------------------------------------------------ providers
    def _claude_call(self, model: str, prompt: str, system: Optional[str], max_tokens: int, *,
                     cache_system: bool = False, thinks: bool | None = None) -> tuple[str, Usage]:
        if thinks if thinks is not None else bool(_THINKS_BY_DEFAULT.match(model)):
            # Claude 5-family models think by default and thinking counts toward max_tokens, so a
            # small answer budget (e.g. 16 tokens for a score) ends in stop_reason=max_tokens with
            # no text (measured 2026-11-18: 9/9 haiku-5-5 scoring calls). Keep room for thinking.
            max_tokens = max(max_tokens, THINKING_MIN_TOKENS)
        kwargs: dict = {
            "model": model,
            "max_tokens": max_tokens,
            "messages": [{"role": "user", "content": prompt}],
        }
        if system:
            # The system prompt (VC-OS guard rules + the call site's fixed instructions) is the
            # stable prefix: mark it for prompt caching (F19-NR-18). Prompts shorter than the
            # provider's minimum cacheable length are simply not cached.
            kwargs["system"] = ([{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]
                                if cache_system else system)
        msg = self._claude.messages.create(**kwargs)
        u = getattr(msg, "usage", None)
        usage = Usage(int(getattr(u, "input_tokens", 0) or 0), int(getattr(u, "output_tokens", 0) or 0),
                      int(getattr(u, "cache_creation_input_tokens", 0) or 0),
                      int(getattr(u, "cache_read_input_tokens", 0) or 0))
        return claude_text(msg), usage

    def _claude_complete(self, model: str, prompt: str, system: Optional[str], max_tokens: int) -> str:
        """Pinned-model call used by the evaluation tools (tools/eval)."""
        return self._claude_call(model, prompt, system, max_tokens)[0]

    def _ollama_call(self, model: str, prompt: str, system: Optional[str], max_tokens: int,
                     json_schema: Optional[dict] = None, think=None) -> tuple[str, Usage]:
        # A reasoning model spends tokens on its reasoning before the answer; Ollama counts both against
        # num_predict, so a small answer budget (e.g. 16 for a score) left gpt-oss with an empty answer
        # (found 2026-11-26). Reasoning gets its own allowance on top of the answer budget.
        reasoning = think not in (None, False)
        extra = int(os.getenv("OLLAMA_REASONING_TOKENS") or "1024") if reasoning else 0
        payload: dict = {
            "model": model,
            "prompt": prompt,
            "stream": False,
            "options": {"num_predict": max_tokens + extra},
        }
        if system:
            payload["system"] = system
        if json_schema is not None:
            payload["format"] = json_schema
        if think is not None:                   # reasoning models: catalog ollama_think (2026-11-26)
            payload["think"] = think
        # CPU-only hosts run larger local models slowly; the limit is configurable (default unchanged)
        timeout = float(os.getenv("OLLAMA_TIMEOUT_SECONDS") or "120")
        resp = httpx.post(f"{self._ollama_base}/api/generate", json=payload, timeout=timeout)
        resp.raise_for_status()
        data = resp.json()
        return data["response"], Usage(int(data.get("prompt_eval_count") or 0), int(data.get("eval_count") or 0))

    def _ollama_complete(self, prompt: str, system: Optional[str], max_tokens: int,
                         json_schema: Optional[dict] = None) -> str:
        """Pinned-model call used by the evaluation tools (tools/eval); model = ``self._ollama_model``.
        Uses the catalog entry's ``ollama_think`` when the model is in the catalog (also disabled entries)."""
        from shared.llm.catalog import catalog

        entry = next((m for m in catalog().models if m.key == f"ollama:{self._ollama_model}"), None)
        return self._ollama_call(self._ollama_model, prompt, system, max_tokens, json_schema,
                                 think=entry.ollama_think if entry else None)[0]


# Module-level singleton
llm_router = LLMRouter()
