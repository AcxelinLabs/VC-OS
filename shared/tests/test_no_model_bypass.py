"""F02-NR-01 static check: every model call goes through the AI guard.

Service code (``services/*/app``, including agent-runtime) must not call a model provider
directly — no Anthropic SDK, no Ollama HTTP endpoints, no LLMRouter. Only ``shared/llm``
may do that; services receive a ``BoundGuard``. Tests and eval tooling are out of scope.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

FORBIDDEN = {
    "anthropic_sdk": re.compile(r"^\s*(import anthropic|from anthropic\b)", re.M),
    "ollama_http": re.compile(r"/api/(generate|chat|embeddings|embed)\b"),
    "llm_router": re.compile(r"\bLLMRouter\b|\bllm_router\b"),
    "openai_sdk": re.compile(r"^\s*(import openai|from openai\b)", re.M),
}


def _service_sources() -> list[Path]:
    files = list(ROOT.glob("services/*/app/**/*.py"))
    return [p for p in files if "__pycache__" not in p.parts]


def _violations(files, root: Path = ROOT) -> list[str]:
    found = []
    for path in files:
        text = path.read_text(encoding="utf-8", errors="replace")
        for name, pattern in FORBIDDEN.items():
            for match in pattern.finditer(text):
                line = text.count("\n", 0, match.start()) + 1
                found.append(f"{path.relative_to(root).as_posix()}:{line} {name}")
    return found


def test_service_code_never_calls_a_model_provider_directly():
    files = _service_sources()
    assert len(files) > 50, "scan found too few files — the glob is wrong"
    assert _violations(files) == []


def test_the_check_detects_each_bypass(tmp_path):
    bad = tmp_path / "bad.py"
    bad.write_text("import anthropic\nfrom shared.llm.client import LLMRouter\n"
                   "httpx.post(f'{base}/api/embeddings')\n", encoding="utf-8")
    assert {v.split()[-1] for v in _violations([bad], tmp_path)} == {"anthropic_sdk", "llm_router", "ollama_http"}
