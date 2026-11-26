"""Generates narrative portfolio reports through the AI guard (specs F02-T04)."""

from __future__ import annotations

import json

from shared.llm.client import TaskType
from shared.llm.guard import BoundGuard

SYSTEM = (
    "You are a senior VC portfolio analyst. Write clear, data-driven reports in a professional tone. "
    "Structure the report with: Executive Summary, Companies Requiring Attention, Portfolio Highlights, "
    "and Recommendations. Use only the portfolio records provided."
)
INSTRUCTIONS = (
    "Write a concise portfolio update report in markdown from the portfolio records below (one record per "
    "company). Highlight companies that need attention (low health scores or critical/high alerts) and give "
    "actionable recommendations."
)


class ReportGenerator:
    """Produces a narrative summary of portfolio health."""

    def generate_portfolio_report(self, companies: list[dict], llm: BoundGuard) -> tuple[str, bool]:
        """Return (markdown report, review_required).

        Company records (names, alert titles, KPI values) come from tenant data that partly
        originates in founder documents, so each record is an untrusted item. Model or guard
        failures propagate — no placeholder report is produced.
        """
        if not companies:
            return "No portfolio companies available for report generation.", False

        records = [
            llm.untrusted(json.dumps({
                "company": c.get("name"),
                "health_score": c.get("health_score"),
                "alerts": [{"severity": a.get("severity"), "title": a.get("title")} for a in c.get("alerts") or []],
                "kpis": c.get("kpis") or {},
            }, sort_keys=True, default=str), source="record", ref=f"company-{i}")
            for i, c in enumerate(companies)
        ]
        result = llm.for_purpose("portfolio.report").complete(
            TaskType.MEMO_DRAFT, INSTRUCTIONS, untrusted=records, system=SYSTEM, max_tokens=4096)
        return result.text, result.review_required
