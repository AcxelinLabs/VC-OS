"""F19 operational checks: tracing span (NR-11), key rotation + no keys in the repository (NR-09),
catalog model ids exist at the providers (NR-14)."""

import os
import re
from pathlib import Path

import httpx
import pytest

from shared.llm.catalog import load_catalog
from shared.llm.gateway import ModelGateway
from shared.llm.policy import RequestContext

ROOT = Path(__file__).resolve().parents[2]


# ------------------------------------------------------------------ tracing (NR-11)
def test_each_decision_is_traced_without_content(monkeypatch):
    monkeypatch.delenv("OTEL_SDK_DISABLED", raising=False)            # the test runner disables the SDK globally
    from opentelemetry import trace
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    import shared.llm.gateway as gateway_module

    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    original = gateway_module._tracer
    gateway_module._tracer = provider.get_tracer("test")
    try:
        ModelGateway().decide(RequestContext(tenant_id="fund-a", task_type="analysis", roles=("viewer",)))
        ModelGateway().decide(RequestContext(tenant_id="fund-a", task_type="analysis", roles=("analyst",)))
    finally:
        gateway_module._tracer = original
    denied, allowed = exporter.get_finished_spans()
    assert denied.name == "llm.gateway.decide"
    assert (denied.attributes["vcos.decision"], denied.attributes["vcos.reason"]) == ("DENY", "ROLE_READ_ONLY")
    assert allowed.attributes["vcos.chain"][0] == "anthropic:claude-sonnet-5-5"
    assert set(allowed.attributes) <= {"vcos.tenant_id", "vcos.task_type", "vcos.data_class", "vcos.persona",
                                       "vcos.decision", "vcos.reason", "vcos.rule_id", "vcos.policy_version",
                                       "vcos.provisional", "vcos.chain"}          # no prompt / content / user
    assert trace.get_tracer_provider() is not provider


# ------------------------------------------------------------------ secrets (NR-09)
def test_a_rotated_key_is_used_without_a_restart(monkeypatch):
    from shared.llm.client import LLMRouter

    router = LLMRouter()
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-old")
    first = router._claude
    assert router._claude is first                                    # unchanged key: same client
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-new")
    second = router._claude
    assert second is not first and second.api_key == "test-key-new"
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    with pytest.raises(RuntimeError, match="ask the owner"):
        router._claude


_KEY_PATTERNS = [re.compile(p) for p in (r"sk-ant-[A-Za-z0-9_\-]{20,}", r"tvly-[A-Za-z0-9]{24,}",
                                         r"AKIA[0-9A-Z]{16}")]
_SKIP_DIRS = {".git", "node_modules", ".next", "__pycache__", ".venv", "venv", "test-results", "playwright-report",
              ".pytest_cache", ".mypy_cache", ".ruff_cache"}


def test_no_api_keys_in_repository_files():
    """Keys live only in the local .env (gitignored + dockerignored)."""
    hits, scanned = [], 0
    for folder, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in _SKIP_DIRS]            # prune: never walk .venv / node_modules
        for name in files:
            path = Path(folder) / name
            if name == ".env" or path.stat().st_size > 2_000_000:
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue
            scanned += 1
            hits += [f"{path.relative_to(ROOT)}: {p.pattern}" for p in _KEY_PATTERNS if p.search(text)]
    assert scanned > 500                                              # the scan really covered the repository
    assert hits == [], hits                                           # the pattern, never the matched value


def test_env_file_is_excluded_from_git_and_docker():
    for ignore in (".gitignore", ".dockerignore"):
        lines = {line.strip() for line in (ROOT / ignore).read_text(encoding="utf-8").splitlines()}
        assert ".env" in lines, ignore


# ------------------------------------------------------------------ model ids exist (NR-14)
def test_catalog_ollama_models_exist_locally():
    from shared.testing_live import require_ollama

    # only models the router may use; disabled candidates (being measured) need not be installed
    names = [m.model for m in load_catalog().models if m.provider == "ollama" and m.status == "active"]
    require_ollama(*names)                                            # fails (not skips) when a model is missing


def test_catalog_anthropic_model_ids_exist():
    """Models API listing (a paid-provider endpoint: paused with the other Anthropic tests)."""
    from shared.testing_live import require_paid_api

    require_paid_api("anthropic")
    resp = httpx.get("https://api.anthropic.com/v1/models?limit=1000", timeout=30,
                     headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"})
    resp.raise_for_status()
    available = {m["id"] for m in resp.json()["data"]}
    missing = [m.model for m in load_catalog().models if m.provider == "anthropic" and m.model not in available]
    assert missing == [], f"catalog ids not offered by the Models API: {missing}"
