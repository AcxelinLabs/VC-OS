from typing import Literal

from pydantic import BaseModel

from shared.llm.client import TaskType
from shared.llm.guard import BoundGuard
from shared.utils.logging import get_logger

logger = get_logger(__name__)

FRAMEWORKS = ["gdpr", "soc2", "hipaa"]


class FrameworkStatus(BaseModel):
    status: Literal["compliant", "partial", "non_compliant", "not_applicable"]
    gaps: list[str]


class ComplianceResult(BaseModel):
    """The only shape accepted from the model (F02-NR-04)."""

    gdpr: FrameworkStatus
    soc2: FrameworkStatus
    hipaa: FrameworkStatus

_SYSTEM_PROMPT = """You are a compliance analyst for a venture capital firm.
Analyze the provided documents for signals of compliance with key frameworks.

Check for signals related to these frameworks:
- GDPR: data processing agreements, privacy policies, consent mechanisms,
  data subject rights, breach notification procedures, DPO appointment
- SOC2: access controls, encryption, monitoring, incident response,
  change management, risk assessment
- HIPAA: PHI handling, BAA agreements, encryption at rest/transit,
  audit logging, minimum necessary principle

For each framework, respond with:
- status: "compliant", "partial", "non_compliant", or "not_applicable" (framework does not apply)
- gaps: list of specific missing items

Respond ONLY with a JSON object with keys "gdpr", "soc2", "hipaa",
each containing {"status": string, "gaps": [string]}.
"""


class ComplianceChecker:
    """Checks document text against compliance frameworks."""

    def check_compliance(self, documents_text: list[str], llm: BoundGuard) -> dict:
        """Assess compliance signals through the AI guard (F02).

        Each document is a separate untrusted item. The answer must match
        :class:`ComplianceResult` (all three frameworks, allowed statuses); otherwise the
        guard retries once and raises ``GuardOutputInvalid`` — the old "no data" fallback for a
        failed call is gone (it was indistinguishable from a real "non-compliant"). Documents
        containing C4 data (e.g. PHI) are blocked by the guard and need human handling.
        No documents → rule-based "no documents" result, without a model call.
        """
        docs = [d for d in (documents_text or []) if d and d.strip()]
        if not docs:
            return self._no_data_result()

        result = llm.for_purpose("risk.compliance").complete(
            # Measured 2026-11-18 (tools/eval/model_quality.py compliance, 3 cases x 3 runs,
            # evals/model_quality/compliance-2026-11-19.json): llama3.2 33%, haiku-5-5 78%,
            # sonnet-4-6 100%, sonnet-5-5 100%. Cheapest tier meeting the floor = ANALYSIS (R-LLM-05).
            TaskType.ANALYSIS,
            "Assess the documents below for compliance signals as instructed.",
            untrusted=[llm.untrusted(d, source="document", ref=f"doc-{i}") for i, d in enumerate(docs)],
            system=_SYSTEM_PROMPT,
            max_tokens=4096,
            output=ComplianceResult,
        )
        return result.data.model_dump()

    def _no_data_result(self) -> dict:
        """Return default result when no documents provided."""
        return {
            fw: {
                "status": "non_compliant",
                "gaps": [f"No documents available for {fw.upper()} assessment"],
            }
            for fw in FRAMEWORKS
        }
