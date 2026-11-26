import re
from dataclasses import dataclass

from pydantic import BaseModel, Field

from shared.llm.client import TaskType
from shared.llm.guard import BoundGuard


@dataclass
class ParsedFinancials:
    arr: float | None = None
    mrr: float | None = None
    burn_rate: float | None = None
    cash_on_hand: float | None = None
    cac: float | None = None
    ltv: float | None = None
    gross_margin_pct: float | None = None
    net_revenue_retention: float | None = None
    churn_rate_pct: float | None = None
    headcount: int | None = None
    period: str | None = None
    raw_text: str = ""


_UNIT_WORDS = {
    "k": 1_000, "thousand": 1_000,
    "m": 1_000_000, "mm": 1_000_000, "mn": 1_000_000, "mio": 1_000_000, "million": 1_000_000, "millions": 1_000_000,
    "b": 1_000_000_000, "bn": 1_000_000_000, "billion": 1_000_000_000, "billions": 1_000_000_000,
}


def normalize_currency_string(value: str) -> float | None:
    """Convert '$2.4M' -> 2400000.0, '180K' -> 180000.0, '1.2B', '2.4 million', '$1.2bn', '1,200,000'."""
    if not value or not isinstance(value, str):
        return None
    cleaned = re.sub(r"[,\s]|[$€£¥]|usd|eur|gbp", "", value.strip().lower())
    match = re.match(r"^([+-]?\d+(?:\.\d+)?)([a-z]*)$", cleaned)
    if not match:
        return None
    number, unit = float(match.group(1)), match.group(2)
    if unit and unit not in _UNIT_WORDS:
        return None
    return number * _UNIT_WORDS.get(unit, 1)


MAX_TEXT_CHARS = 4000
_MONEY_FIELDS = ("arr", "mrr", "burn_rate", "cash_on_hand", "cac", "ltv")


class ExtractedFinancials(BaseModel):
    """The only shape accepted from the model (F02-NR-04).

    Money fields are the figure COPIED VERBATIM from the document ("$180K", "2.4 million") and
    converted by :func:`normalize_currency_string` — the model does no unit arithmetic. Added
    2026-11-18 after a live run where llama3.2 turned "$180K" into 18000.
    """

    arr: str | float | None = Field(default=None, description="Annual recurring revenue, copied as written")
    mrr: str | float | None = Field(default=None, description="Monthly recurring revenue, copied as written")
    burn_rate: str | float | None = Field(default=None, description="Monthly net burn, copied as written")
    cash_on_hand: str | float | None = Field(default=None, description="Cash in the bank, copied as written")
    cac: str | float | None = Field(default=None, description="Customer acquisition cost, copied as written")
    ltv: str | float | None = Field(default=None, description="Customer lifetime value, copied as written")
    gross_margin_pct: float | None = Field(default=None, ge=-100, le=100, description="Gross margin in percent")
    net_revenue_retention: float | None = Field(default=None, ge=0, le=1000, description="NRR in percent")
    churn_rate_pct: float | None = Field(default=None, ge=0, le=100, description="Churn rate in percent")
    headcount: int | None = Field(default=None, ge=0,
                                  description="Number of employees / team members / staff / FTEs")
    period: str | None = Field(default=None, description="Reporting period, e.g. 'Q1 2024'")


class FinancialParser:
    def parse(self, text: str, llm: BoundGuard) -> ParsedFinancials:
        """Extract structured financials through the AI guard (F02).

        The document is untrusted founder content. Output must match
        :class:`ExtractedFinancials`; money strings are normalised by rule. A failed call or
        invalid output twice raises — the old empty-metrics fallback was stored as a real
        snapshot and anomaly detection then reported "no anomalies" (F02-R-04).
        Only the first ``MAX_TEXT_CHARS`` characters are sent (unchanged limit).
        """
        excerpt = text[:MAX_TEXT_CHARS]
        result = llm.for_purpose("financial.extract").complete(
            TaskType.EXTRACTION_PRECISE,  # exact numbers matter; see TaskType docs for the evidence
            "Extract the financial metrics stated in the document. For money metrics (arr, mrr, burn_rate, "
            "cash_on_hand, cac, ltv) copy the figure exactly as written, including currency sign and unit "
            "(e.g. \"$180K\", \"$2.4M\"); do not convert or calculate. Use null for any metric that is not "
            "stated; do not estimate. Percentages as numbers (e.g. 72 for 72%).",
            untrusted=[llm.untrusted(excerpt, source="document", ref="financials")],
            output=ExtractedFinancials,
        )
        data = result.data.model_dump()
        for name in _MONEY_FIELDS:
            if isinstance(data.get(name), str):
                data[name] = normalize_currency_string(data[name])
        return ParsedFinancials(raw_text=excerpt, **data)
