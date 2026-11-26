from typing import Literal

from pydantic import BaseModel

from shared.llm.client import TaskType
from shared.llm.guard import BoundGuard
from shared.utils.logging import get_logger

logger = get_logger(__name__)

CLAUSE_TYPES = [
    "ip_assignment",
    "non_compete",
    "change_of_control",
    "indemnification",
    "termination",
    "data_privacy",
]

ClauseType = Literal["ip_assignment", "non_compete", "change_of_control", "indemnification", "termination",
                     "data_privacy"]


class Clause(BaseModel):
    """One clause verdict — the only shape accepted from the model (F02-NR-04)."""

    clause_type: ClauseType
    present: bool
    excerpt: str | None = None
    risk_level: Literal["low", "medium", "high", "critical"]

_SYSTEM_PROMPT = """You are a legal contract analyst for a venture capital firm.
Analyze the provided contract text and extract information about key clauses.

For each clause type listed below, determine:
1. Whether it is present in the contract
2. A brief excerpt if present
3. A risk level (low, medium, high, critical)

Clause types to check: ip_assignment, non_compete, change_of_control,
indemnification, termination, data_privacy

Respond ONLY with a JSON array of objects, each with keys:
"clause_type", "present" (boolean), "excerpt" (string or null), "risk_level" (string)

If a clause is missing entirely, set present=false and risk_level based on
importance (ip_assignment missing = "high", others missing = "medium").
"""


class ContractAnalyzer:
    """Analyzes contract text to extract clause information and risk flags."""

    def analyze_contract(self, text: str, llm: BoundGuard, ref: str | None = None) -> list[dict]:
        """Extract clause information from a contract through the AI guard (F02).

        The contract is untrusted third-party text (delimited data; injection → review flag).
        The answer must be a list of :class:`Clause`; otherwise the guard retries once and
        raises ``GuardOutputInvalid``. There is no "empty analysis" fallback for a failed
        model call any more — that looked identical to "no clauses found" (F02-R-04).
        An empty document is still answered by rule (every clause missing), without a call.
        """
        if not text or not text.strip():
            return self._empty_analysis()

        result = llm.for_purpose("risk.contract").complete(
            TaskType.ANALYSIS,
            "Analyse the contract in the document below as instructed.",
            untrusted=[llm.untrusted(text, source="document", ref=ref)],
            system=_SYSTEM_PROMPT,
            max_tokens=4096,
            output=list[Clause],
        )
        clauses = [clause.model_dump() for clause in result.data]
        return self._apply_risk_overrides(clauses)

    def _empty_analysis(self) -> list[dict]:
        """Return default analysis when no text or LLM fails."""
        return [
            {
                "clause_type": ct,
                "present": False,
                "excerpt": None,
                "risk_level": "high" if ct == "ip_assignment" else "medium",
            }
            for ct in CLAUSE_TYPES
        ]

    def _apply_risk_overrides(self, clauses: list[dict]) -> list[dict]:
        """Apply business rules to override LLM risk levels."""
        clause_map = {c["clause_type"]: c for c in clauses}

        # Missing IP assignment is always high risk
        ip = clause_map.get("ip_assignment")
        if ip and not ip["present"]:
            ip["risk_level"] = "high"

        # Ensure all expected clause types are represented
        for ct in CLAUSE_TYPES:
            if ct not in clause_map:
                clauses.append({
                    "clause_type": ct,
                    "present": False,
                    "excerpt": None,
                    "risk_level": "high" if ct == "ip_assignment" else "medium",
                })

        return clauses
