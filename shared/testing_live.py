"""Live-test helpers (rules R-EV-07/R-EV-08): real providers, no fakes.

Live tests run when ``VCOS_LIVE_TESTS=1``. A missing credential FAILS the test with an
instruction to ask the owner — it never silently skips (R-EV-07). Provider endpoints come
from the environment (``ANTHROPIC_API_KEY``, ``OLLAMA_BASE_URL``, ``TAVILY_API_KEY``).
"""

from __future__ import annotations

import os
from pathlib import Path

import httpx
import pytest

from shared.llm.guard import BoundGuard, GuardContext, GuardedLLM

LIVE = os.getenv("VCOS_LIVE_TESTS") == "1"


def require_live(*env_names: str) -> None:
    """Skip when live tests are not enabled; FAIL when enabled but a credential is missing."""
    if not LIVE:
        pytest.skip("live tests not enabled (set VCOS_LIVE_TESTS=1)")
    missing = [n for n in env_names if not os.getenv(n)]
    if missing:
        pytest.fail(f"Missing credential(s) {missing} — ask the owner for them (rule R-EV-07); "
                    "live tests must not be skipped or simulated.")


def require_ollama(*models: str) -> None:
    require_live()
    base = os.getenv("OLLAMA_BASE_URL", "http://ollama:11434")
    try:
        tags = httpx.get(f"{base}/api/tags", timeout=10).json()
    except Exception as exc:  # noqa: BLE001
        pytest.fail(f"Ollama not reachable at {base} ({type(exc).__name__}) — start it; live tests are required")
    names = {m["name"] for m in tags.get("models", [])}
    # "llama3.2" means "llama3.2:latest"; a tagged name ("gpt-oss:20b") must match exactly (fixed 2026-11-26:
    # the tag used to be stripped from installed names, so tagged models never matched)
    have = names | {n.removesuffix(":latest") for n in names}
    absent = [m for m in models if m not in have]
    if absent:
        pytest.fail(f"Ollama models {absent} are not pulled — pull them; live tests are required")


def live_guard(tenant: str = "live-test-tenant", purpose: str = "live", roles: tuple[str, ...] = ("analyst",)) -> BoundGuard:
    """The REAL guard in front of the REAL model gateway (routing policy + catalog, F19) as a VC analyst."""
    from shared.llm.gateway import ModelGateway

    return GuardedLLM(ModelGateway()).bind(GuardContext(tenant_id=tenant, purpose=purpose, user_sub="live-test",
                                                        roles=roles))


# ------------------------------------------------------------------ paid-API pause (owner decision 2026-11-19)
PAID_PAUSE_REASON = "PAID-API PAUSED"
_BASELINE = Path(__file__).resolve().parents[1] / "evals" / "live_baseline.json"


def require_paid_api(*providers: str) -> None:
    """Mark a test that calls a PAID API ("anthropic", "tavily").

    Owner decision 2026-11-19: paid-API tests ran once for real (``evals/live_baseline.json``) and
    are paused until deployment. With ``VCOS_PAID_API_PAUSED=1`` they skip with a reason that
    ``tools/ci/run_tests.py`` reports as *paused* (never as passed, and only accepted while the
    baseline record exists). Without the flag they run live, and a missing key FAILS (R-EV-07).
    """
    if os.getenv("VCOS_PAID_API_PAUSED") == "1":
        if not LIVE:
            pytest.skip("live tests not enabled (set VCOS_LIVE_TESTS=1)")
        if not _BASELINE.exists():
            pytest.fail("paid-API tests are paused but evals/live_baseline.json (their last real run) is missing")
        pytest.skip(f"{PAID_PAUSE_REASON} until deployment (owner decision 2026-11-19; providers: "
                    f"{', '.join(providers) or 'anthropic'}); last real run: evals/live_baseline.json")
    keys = {"anthropic": "ANTHROPIC_API_KEY", "tavily": "TAVILY_API_KEY"}
    require_live(*(keys[p] for p in providers if p in keys))
