"""Named-entity recognition through the AI guard (specs F02-T04/T07).

The document text is untrusted third-party content: it is sent as delimited data via
:class:`shared.llm.guard.BoundGuard` (injection scan, contact-detail redaction, C4 block,
tenant check, content-free audit) and the model's reply must match :class:`NERResult`.
A failed call or invalid output twice RAISES — the old code returned ``[]``, which the
pipeline recorded as "this document mentions no entities" (F02-R-04 fail closed).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, Field

from shared.llm.client import TaskType
from shared.llm.guard import BoundGuard
from shared.utils.logging import get_logger

logger = get_logger(__name__)

# Maximum number of characters sent to the model in a single call (unchanged limit).
_MAX_TEXT_CHARS = 4000

PURPOSE = "entity.ner"

EntityType = Literal["startup", "founder", "investor", "round", "sector", "product", "competitor"]

_SYSTEM_PROMPT = "You are a VC analyst who extracts named entities from documents."

_INSTRUCTIONS = (
    "List every named entity the document mentions, with its type:\n"
    "- startup: a company being described or invested in\n"
    "- founder: a person who founded or leads a startup\n"
    "- investor: a fund, firm or angel investor\n"
    "- round: a financing round, e.g. \"Seed\", \"Series A\"\n"
    "- sector: an industry or market, e.g. \"fintech\"\n"
    "- product: a named product\n"
    "- competitor: a company named as a competitor\n"
    "Copy each name exactly as written in the document. Do not invent entities that are not "
    "mentioned. confidence is how sure you are (0 to 1). context is the short phrase from the "
    "document where the entity appears. Return an empty list if there are none."
)


class NEREntity(BaseModel):
    type: EntityType
    name: str = Field(min_length=1, max_length=300, description="Name exactly as written")
    confidence: float = Field(ge=0, le=1)
    context: str = Field(default="", max_length=500, description="Short phrase where it appears")


class NERResult(BaseModel):
    """The only shape accepted from the model (F02-NR-04)."""

    entities: list[NEREntity] = Field(default_factory=list, max_length=200)


@dataclass
class ExtractedEntity:
    """A single entity extracted from raw text by the NER pipeline."""

    entity_type: str
    name: str
    confidence: float
    context: str = field(default="")


def extract_entities(text: str, llm: BoundGuard) -> list[ExtractedEntity]:
    """Extract named entities from *text* (truncated to ``_MAX_TEXT_CHARS``).

    Empty text returns ``[]`` without a model call. Raises ``GuardBlocked`` (C4 content,
    foreign-tenant canary), ``GuardOutputInvalid`` (invalid output twice) or the provider
    error — never a silent empty result.
    """
    if not text or not text.strip():
        return []
    excerpt = text[:_MAX_TEXT_CHARS]
    result = llm.for_purpose(PURPOSE).complete(
        # llama3.2 (EXTRACTION) missed required entities in 1 of 12 eval runs — below the floor;
        # evidence in the TaskType.EXTRACTION_PRECISE comment (rules R-LLM-04/05).
        TaskType.EXTRACTION_PRECISE,
        _INSTRUCTIONS,
        untrusted=[llm.untrusted(excerpt, source="document", ref="ner")],
        system=_SYSTEM_PROMPT,
        output=NERResult,
    )
    return ground_entities(result.data.entities, excerpt)


def _norm(text: str) -> str:
    return " ".join(text.casefold().split())


def ground_entities(items: list[NEREntity], excerpt: str) -> list[ExtractedEntity]:
    """Keep only entities whose name occurs in the text that was sent (rule-based grounding,
    F02-NR-05). Added 2026-11-18 after a live llama3.2 run returned an entity named "none"
    that is not in the document. Duplicates (same type and name) are collapsed."""
    haystack = _norm(excerpt)
    seen: set[tuple[str, str]] = set()
    entities: list[ExtractedEntity] = []
    dropped = 0
    for item in items:
        name = item.name.strip()
        key = (item.type, _norm(name))
        if not name or key in seen:
            continue
        if key[1] not in haystack:
            dropped += 1
            continue
        seen.add(key)
        entities.append(ExtractedEntity(entity_type=item.type, name=name,
                                        confidence=item.confidence, context=item.context.strip()))
    if dropped:
        logger.info("ner_ungrounded_entities_dropped", count=dropped)  # count only, no names
    return entities
