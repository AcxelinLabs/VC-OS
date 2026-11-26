"""One document-type vocabulary for ingestion, RAG and every consumer (specs F27-T02).

Before this, ingestion produced ``financial_model`` while RAG looked up ``financial``,
so spreadsheets were chunked as plain paragraphs
(``services/ingestion/app/core/metadata_extractor.py`` vs ``services/rag/app/core/rag_service.py``).

The values below are the types the current classifier produces, plus ``memo``.
The wider startup-document taxonomy in ``specs/features/F27-document-types-chunking/
requirements.md`` §2 is added in F27-T06 after owner approval.
"""

from __future__ import annotations

from enum import StrEnum


class DocType(StrEnum):
    PITCH_DECK = "pitch_deck"
    FINANCIAL_MODEL = "financial_model"
    LEGAL = "legal"
    REPORT = "report"
    MEMO = "memo"
    EMAIL = "email"
    DOCUMENT = "document"  # generic fallback
    # F30: a fund policy (VC workspace) — set ONLY by the policy route, never by the classifier,
    # a user-supplied value, web research or an agent (F30-NR-06, F30-R-03).
    FUND_POLICY = "fund_policy"


# F30-NR-20 / D8: documents of these types are never deleted by retention or the delete route;
# only whole-tenant erasure (F01-T11) removes them.
UNDELETABLE_DOC_TYPES: frozenset[str] = frozenset({DocType.FUND_POLICY.value})
# F30-NR-06: types no classifier and no caller-supplied value may produce.
RESERVED_DOC_TYPES: frozenset[str] = frozenset({DocType.FUND_POLICY.value})


def assignable_doc_type(value: object) -> DocType:
    """``normalize_doc_type`` for values that come from a classifier or a caller: a reserved type
    (e.g. a startup document claiming to be the fund policy) becomes the generic DOCUMENT."""
    doc_type = normalize_doc_type(value)
    return DocType.DOCUMENT if doc_type.value in RESERVED_DOC_TYPES else doc_type


# Older spellings still found in code/data; mapped, never produced.
_ALIASES: dict[str, DocType] = {
    "financial": DocType.FINANCIAL_MODEL,
    "deck": DocType.PITCH_DECK,
}

CLASSIFIER_VERSION = "keywords-v1"
DEFAULT_SENSITIVITY = "confidential"


def normalize_doc_type(value: object) -> DocType:
    """Map any stored/legacy value to a DocType; unknown or empty → DOCUMENT."""
    if isinstance(value, DocType):
        return value
    text = str(value or "").strip().lower()
    if text in _ALIASES:
        return _ALIASES[text]
    try:
        return DocType(text)
    except ValueError:
        return DocType.DOCUMENT
