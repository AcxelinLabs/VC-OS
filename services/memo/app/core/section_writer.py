"""Generate individual memo sections through the AI guard (specs F02-T04/T07/T09).

Section instructions are VC-OS text. Everything about the startup — its name, every evidence
chunk, the screening/financial/market records — is untrusted data and is passed as separate
tenant-tagged items (never formatted into the instructions). The recommendation section
returns validated JSON so the decision is never guessed from free text.
"""
from __future__ import annotations

import json
from typing import Literal

from pydantic import BaseModel, Field

from shared.llm.client import TaskType
from shared.llm.guard import BoundGuard
from shared.utils.logging import get_logger

logger = get_logger(__name__)

# section → (instructions, which context records it uses)
SECTION_PROMPTS: dict[str, tuple[str, tuple[str, ...]]] = {
    "company_overview": (
        "Write a concise company overview: mission, founding date if known, location, and a brief "
        "description of what the company does.", ()),
    "problem_solution": (
        "Describe the problem the company solves and its proposed solution. Explain why the problem "
        "matters and how the solution is differentiated.", ()),
    "market": (
        "Analyse the market opportunity: TAM/SAM/SOM estimates where available, growth trends and "
        "key market dynamics.", ("market_data",)),
    "product": (
        "Describe the product and its key features: technology, product-market-fit indicators and "
        "roadmap if available.", ()),
    "traction": (
        "Summarise traction and key metrics: revenue, user growth, retention, partnerships and other "
        "proof points.", ("financial_data",)),
    "competition": (
        "Analyse the competitive landscape: direct and indirect competitors, moats and positioning.",
        ("market_data",)),
    "risks": (
        "Identify key risks of investing: market, execution, technology, regulatory and other "
        "relevant risks.", ("score_data",)),
    "team": (
        "Evaluate the founding team: relevant experience, domain expertise, track record and team "
        "completeness.", ()),
    "financials": (
        "Summarise financial health and projections: burn rate, runway, revenue trajectory and key "
        "financial metrics.", ("financial_data",)),
    "recommendation": (
        "Give an investment recommendation that synthesises all findings: advance, watch or pass, "
        "justified with specific evidence. Reply with ONLY JSON: "
        '{"recommendation": "advance|watch|pass", "text": "<the recommendation section>"}',
        ("score_data", "financial_data", "market_data")),
}

SYSTEM_PROMPT = (
    "You are a VC investment analyst writing an IC memo section. Base every factual statement only "
    "on the provided documents and records; if they do not support a statement, do not make it. "
    # Grounding rules (F02-T09): every fact sentence is checked against the sources and labelled
    # [unsupported] if it adds anything; the live evaluation (2026-11-19) showed most labels came
    # from sentences that mixed a sourced fact with background knowledge or added qualifiers.
    "Write each factual sentence or bullet so that it states only what the sources say, in their "
    "terms: do not add qualifiers the sources do not use (only, exclusively, annual, first, largest), "
    "do not attach dates or periods the sources do not attach, do not compute new figures (growth "
    "rates, multiples, durations), and do not add general industry knowledge. Put your analysis and "
    "opinions in separate sentences that contain no new facts."
)


class RecommendationSection(BaseModel):
    recommendation: Literal["advance", "watch", "pass"]
    text: str = Field(min_length=1)


class SectionWriter:
    """Generates individual memo sections via the AI guard."""

    def write_section(self, section_name: str, context: dict, llm: BoundGuard) -> tuple[str, str | None]:
        """Write one section. Returns (section_text, recommendation or None).

        ``context`` keys: ``startup_name``, ``rag_chunks`` (list of {text, chunk_id, ...}),
        and optional ``score_data`` / ``financial_data`` / ``market_data`` dicts.
        Raises ``KeyError`` for an unknown section and propagates guard/provider failures —
        an error message is never written into a memo as if it were content (F02-R-04).
        """
        instructions, records = SECTION_PROMPTS[section_name]
        untrusted = [llm.untrusted(f"Startup name: {context.get('startup_name', '')}", source="record",
                                   ref="startup")]
        for chunk in context.get("rag_chunks", []):
            untrusted.append(llm.untrusted(chunk.get("text", ""), source="document", ref=chunk.get("chunk_id")))
        for key in records:
            data = context.get(key)
            if data:
                untrusted.append(llm.untrusted(json.dumps(data, sort_keys=True, default=str), source="record", ref=key))

        guard = llm.for_purpose(f"memo.section.{section_name}")
        if section_name == "recommendation":
            result = guard.complete(TaskType.IC_MEMO, instructions, untrusted=untrusted, system=SYSTEM_PROMPT,
                                    output=RecommendationSection)
            return result.data.text, result.data.recommendation
        result = guard.complete(TaskType.MEMO_DRAFT, instructions, untrusted=untrusted, system=SYSTEM_PROMPT)
        return result.text, None
