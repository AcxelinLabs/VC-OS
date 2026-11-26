"""Test helper (F02): the REAL GuardedLLM in front of a scripted fake model router.

Service tests use this instead of mocking ``llm.complete`` so that guard behaviour
(wrapping, detection, validation, fail-closed) is exercised. No runtime use.
"""

from __future__ import annotations

from shared.llm.guard import BoundGuard, GuardContext, GuardedLLM


class FakeRouter:
    """Returns scripted responses in order (the last one repeats); records every call."""

    def __init__(self, *responses: str, error: Exception | None = None) -> None:
        self.responses = list(responses) or ["ok"]
        self.error = error
        self.calls: list[dict] = []

    def model_for(self, task_type) -> str:
        return "test:model"

    def complete(self, task_type, prompt, system=None, max_tokens=4096, **kwargs) -> str:
        self.calls.append({"task": task_type, "prompt": prompt, "system": system, **kwargs})
        if self.error is not None:
            raise self.error
        return self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]


def make_guard(*responses: str, error: Exception | None = None, tenant: str = "vc-test",
               purpose: str = "test") -> tuple[BoundGuard, FakeRouter]:
    router = FakeRouter(*responses, error=error)
    return GuardedLLM(router).bind(GuardContext(tenant_id=tenant, purpose=purpose, user_sub="tester")), router
