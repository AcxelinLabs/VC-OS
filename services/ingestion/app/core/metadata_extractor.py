"""Metadata extractor: regex + heuristic extraction (no LLM)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Any, Optional

from shared.utils.logging import get_logger

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Date patterns (ordered most-specific first)
# ---------------------------------------------------------------------------
_DATE_PATTERNS: list[re.Pattern[str]] = [
    # ISO: 2024-01-15
    re.compile(r"\b(\d{4}-\d{2}-\d{2})\b"),
    # US slash: 01/15/2024 or 1/15/2024
    re.compile(r"\b(\d{1,2}/\d{1,2}/\d{4})\b"),
    # Written month: Jan 15, 2024 / January 15 2024 / 15 Jan 2024
    re.compile(
        r"\b(\d{1,2}\s+(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?"
        r"|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
        r"\s+\d{4})\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b((?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?"
        r"|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
        r"\s+\d{1,2},?\s+\d{4})\b",
        re.IGNORECASE,
    ),
    # Year only as fallback
    re.compile(r"\b(20\d{2})\b"),
]

# ---------------------------------------------------------------------------
# Document type classifiers
# ---------------------------------------------------------------------------
_TYPE_KEYWORDS: dict[str, list[str]] = {
    "pitch_deck": [
        "pitch deck", "investor presentation", "seed round", "series a", "series b",
        "fundraising", "term sheet", "cap table", "valuation", "runway",
    ],
    "financial_model": [
        "financial model", "revenue forecast", "p&l", "profit and loss",
        "cash flow", "balance sheet", "income statement", "ebitda", "burn rate",
        "unit economics", "arr", "mrr",
    ],
    "legal": [
        "agreement", "contract", "nda", "non-disclosure", "term sheet",
        "shareholder", "articles of incorporation", "bylaws", "promissory note",
        "convertible note", "safe agreement",
    ],
    "report": [
        "market research", "industry report", "analyst report", "white paper",
        "due diligence", "portfolio update", "quarterly report", "annual report",
    ],
    "email": ["from:", "to:", "subject:", "sent:", "received:"],
}

_EXTENSION_TO_TYPE: dict[str, str] = {
    ".pdf": "document",
    ".docx": "document",
    ".doc": "document",
    ".pptx": "pitch_deck",
    ".ppt": "pitch_deck",
    ".xlsx": "financial_model",
    ".xls": "financial_model",
    ".csv": "financial_model",
    ".html": "report",
    ".htm": "report",
    ".eml": "email",
    ".msg": "email",
    ".txt": "document",
}


@dataclass
class ExtractedMetadata:
    company_name: Optional[str] = None
    document_date: Optional[str] = None
    document_type: Optional[str] = None
    # F27-T01: how sure the rule-based classifier is (0–1); see _classify_with_confidence.
    document_type_confidence: Optional[float] = None
    author: Optional[str] = None
    raw_metadata: dict[str, Any] = field(default_factory=dict)


class MetadataExtractor:
    """Heuristic metadata extractor for VC documents."""

    def extract(
        self,
        text: str,
        filename: str = "",
        raw_metadata: Optional[dict[str, Any]] = None,
    ) -> ExtractedMetadata:
        raw_metadata = raw_metadata or {}
        result = ExtractedMetadata(raw_metadata=raw_metadata)

        result.company_name = self._extract_company_name(text, filename, raw_metadata)
        result.document_date = self._extract_date(text, raw_metadata)
        result.document_type, result.document_type_confidence = self._classify_with_confidence(
            text, filename, raw_metadata
        )
        result.author = self._extract_author(raw_metadata)

        return result

    # ------------------------------------------------------------------
    # Company name
    # ------------------------------------------------------------------

    def _extract_company_name(
        self, text: str, filename: str, raw_metadata: dict[str, Any]
    ) -> Optional[str]:
        # 1. Try "Company: <name>" or "Company Name: <name>" patterns in text
        m = re.search(r"(?:company\s*name?|organization)\s*[:–]\s*([A-Z][^\n,]{2,60})", text, re.IGNORECASE)
        if m:
            return m.group(1).strip()

        # 2. Try to extract from filename (strip extension, replace underscores/hyphens)
        if filename:
            stem = PurePosixPath(filename).stem
            # Remove date-like suffixes: _2024, -Q1-2024, etc.
            stem = re.sub(r"[-_]\d{4}.*$", "", stem)
            stem = re.sub(r"[-_](pitch|deck|model|report|nda|legal|financial).*$", "", stem, flags=re.IGNORECASE)
            candidate = stem.replace("_", " ").replace("-", " ").strip()
            if candidate and len(candidate) >= 2:
                return candidate.title()

        return None

    # ------------------------------------------------------------------
    # Date
    # ------------------------------------------------------------------

    def _extract_date(self, text: str, raw_metadata: dict[str, Any]) -> Optional[str]:
        # Check raw metadata first
        for key in ("CreationDate", "ModDate", "created", "modified"):
            val = raw_metadata.get(key)
            if val and isinstance(val, str):
                return val[:10]  # trim to YYYY-MM-DD if longer

        # Search text
        for pattern in _DATE_PATTERNS:
            m = pattern.search(text)
            if m:
                return m.group(1)

        return None

    # ------------------------------------------------------------------
    # Document type
    # ------------------------------------------------------------------

    def _classify_type(
        self, text: str, filename: str, raw_metadata: dict[str, Any]
    ) -> Optional[str]:
        return self._classify_with_confidence(text, filename, raw_metadata)[0]

    def _classify_with_confidence(
        self, text: str, filename: str, raw_metadata: dict[str, Any]
    ) -> tuple[str, float]:
        """Rule-based classification with a coarse confidence (F27-T01).

        Same decisions as before; the confidence reflects which rule decided:
        specific extension 0.9 · keyword match 0.5–0.85 by hit count · generic fallback 0.3.
        """
        lower_text = text.lower()
        lower_filename = filename.lower()

        # Extension-based classification (high confidence)
        if filename:
            ext = PurePosixPath(filename).suffix.lower()
            if ext in _EXTENSION_TO_TYPE:
                ext_type = _EXTENSION_TO_TYPE[ext]
                # Refine with keyword matching for generic types
                if ext_type != "document":
                    return ext_type, 0.9

        # Keyword-based classification
        scores: dict[str, int] = {doc_type: 0 for doc_type in _TYPE_KEYWORDS}
        for doc_type, keywords in _TYPE_KEYWORDS.items():
            for kw in keywords:
                if kw in lower_text or kw in lower_filename:
                    scores[doc_type] += 1

        best_type = max(scores, key=lambda k: scores[k])
        if scores[best_type] > 0:
            return best_type, min(0.85, 0.4 + 0.15 * scores[best_type])

        # Generic fallback from extension
        if filename:
            ext = PurePosixPath(filename).suffix.lower()
            return _EXTENSION_TO_TYPE.get(ext, "document"), 0.3

        return "document", 0.3

    # ------------------------------------------------------------------
    # Author
    # ------------------------------------------------------------------

    def _extract_author(self, raw_metadata: dict[str, Any]) -> Optional[str]:
        for key in ("Author", "author", "Creator", "creator"):
            val = raw_metadata.get(key)
            if val and isinstance(val, str) and val.strip():
                return val.strip()

        return None
