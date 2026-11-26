"""Attach source citations to claims in memo sections and enforce grounding (F02-NR-05, T09).

Claims are the bullets/sentences of a Markdown section (headings, bold sub-headings and table
header rows are not claims). Two modes:

* production (``ground(..., verifier=...)``):
    1. deterministic hard rule — a claim with a number or a name that appears in NONE of the
       evidence chunks is ``[unsupported]`` (computed figures, background knowledge), no model;
    2. every other claim that may state a fact goes to the verifier (one guarded model call per
       section, ``grounding_verifier.py``), which classifies fact/opinion and decides support
       against the claim's candidate chunks; only fact + supported is cited, fact + not supported
       is labelled, opinion stays plain.
* deterministic only (no verifier: ``attach_citations``, or ``ground`` without one): a claim is
  cited if ONE chunk (or a pair) passes word coverage, numbers (as values: $4.2M = $4,200,000),
  names (acronym-aware), negation and direction checks; uncited deal facts are labelled.

Measured on ``evals/golden/grounding-v1.json`` and on live memo sections with an independent
judge by ``tools/eval/grounding_eval.py``.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any, Callable

from shared.utils.logging import get_logger

logger = get_logger(__name__)

# (claims with candidate chunk ids, {chunk_id: text}) → one Judgement per claim (grounding_verifier.py)
Verifier = Callable[[list[Any], dict[str, str]], list[Any]]


@dataclass
class MemoCitation:
    """A citation linking a claim in the memo to a source document."""

    claim: str
    source_document: str
    source_chunk_id: str
    page_number: int | None
    confidence: float
    # F29-NR-16: the source document's id (to mark the citation when retention deletes it) and that mark
    source_document_id: str | None = None
    source_deleted: bool = False


def _split_sentences(text: str) -> list[str]:
    """Split text into sentences on period, exclamation, or question mark."""
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    return [s.strip() for s in sentences if s.strip()]


UNSUPPORTED_MARK = "[unsupported]"
# A "deal fact" (F02-NR-05): a sentence that asserts something checkable about the company —
# numbers, money, percentages, dates, or named metrics/events. Opinions and transitions are not.
_FACT_PATTERN = re.compile(
    r"\d|[$€£¥]|%|\b(?:arr|mrr|revenue|customers?|users?|clients?|raised|funding|valuation|round|seed|"
    r"series\s+[a-e]|grew|growth|churn|retention|burn|runway|margin|headcount|employees|founded|"
    r"patents?|contracts?|partner\w*|acquired|acquisition|profitab\w*|ebitda|cac|ltv|nrr|gmv|led|"
    r"invest\w*|participat\w*|backed|signed|launched|headquartered|ipo|exit)\b",
    re.IGNORECASE,
)


def is_deal_fact(sentence: str) -> bool:
    """Numbers, money, metric/event words, or a specific named entity after the first word
    ("... utilities in Texas and Nevada"): a checkable claim about a company, person or place."""
    if _FACT_PATTERN.search(sentence):
        return True
    parts = sentence.split(maxsplit=1)
    rest = parts[1] if len(parts) > 1 else ""
    return any(w.lower() not in _STOP for w in _CAPITALISED.findall(rest))


# ------------------------------------------------------------------ stage 1 features
_STOP = frozenset("""
a an the and or but of to in on at by for with from as is are was were be been being has have had
it its this that these those there their they them we our us you your he she his her i me my
which who whom whose what when where why how than then so such also very more most much many
into over under about after before during while per via up out off again further once both each
few other some any all only own same too can will just should would could may might must do does
did done doing yet still already now new
""".split())
_NEGATIONS = frozenset({"not", "no", "never", "none", "without", "nor", "cannot", "neither"})
_UP = frozenset({"grew", "grow", "grows", "growing", "increase", "increased", "increases", "rose", "rise",
                 "rises", "risen", "gained", "expanded", "higher", "improved", "accelerated", "up"})
_DOWN = frozenset({"fell", "fall", "falls", "fallen", "declined", "decline", "declines", "decreased",
                   "decrease", "decreases", "dropped", "drop", "drops", "shrank", "shrunk", "lost",
                   "lower", "worsened", "slowed", "contracted", "down"})
_SCALE = {"k": 1e3, "thousand": 1e3, "m": 1e6, "mm": 1e6, "million": 1e6, "b": 1e9, "bn": 1e9,
          "billion": 1e9, "t": 1e12, "trillion": 1e12}
_NUMBER = re.compile(
    r"(?<![A-Za-z0-9.])(?P<num>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
    r"(?:\s?(?P<scale>thousand|million|billion|trillion|bn|mm|k|m|b|t)\b)?"
    r"(?:\s?(?P<pct>%|percent\b))?", re.IGNORECASE)
_CAPITALISED = re.compile(r"\b[A-Z][A-Za-z0-9&'-]*")
# Scale and currency words are part of a number ("4.2 million dollars"), compared as values.
_NUMBER_WORDS = frozenset({"thousand", "million", "billion", "trillion", "bn", "mm", "dollar", "dollars",
                           "usd", "eur", "euro", "euros", "gbp", "percent", "pct"})


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower().replace("n't", " not"))


def _stem(word: str) -> str:
    for suffix in ("ing", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            return word[: -len(suffix)]
    return word


def _content(text: str, ignore: frozenset[str] = frozenset()) -> set[str]:
    """Content words (stemmed), without stop words, numbers and scale/currency words (numbers are
    compared as values) and without ``ignore`` (the memo's subject company name)."""
    return {_stem(w) for w in _words(text)
            if w not in _STOP and w not in _NUMBER_WORDS and w not in ignore and not w[0].isdigit()}


def _numbers(text: str) -> list[tuple[str, float]]:
    found = []
    for m in _NUMBER.finditer(text):
        value = float(m.group("num").replace(",", ""))
        if m.group("scale"):
            value *= _SCALE[m.group("scale").lower()]
        found.append(("pct" if m.group("pct") else "num", value))
    return found


def _has_number(values: list[tuple[str, float]], wanted: tuple[str, float]) -> bool:
    kind, value = wanted
    return any(k == kind and abs(v - value) <= 1e-9 * max(1.0, abs(value)) for k, v in values)


def _names(sentence: str) -> set[str]:
    """Capitalised words (names, rounds, acronyms, months) after the first word, as written;
    stop words excluded. The first word is capitalised by grammar ("Closed a $12M ...")."""
    parts = sentence.split(maxsplit=1)
    rest = parts[1] if len(parts) > 1 else ""
    return {w for w in _CAPITALISED.findall(rest) if w.lower() not in _STOP}


def _name_in(name: str, chunk_words: list[str], chunk_set: set[str]) -> bool:
    """A name is present if its words are in the chunk; an acronym (ARR, NRR) also if the chunk
    spells it out ("net revenue retention")."""
    if all(w in chunk_set for w in _words(name)):
        return True
    if name.isupper() and 2 <= len(name) <= 6:
        letters = name.lower()
        content = [w for w in chunk_words if w not in _STOP]
        return any("".join(w[0] for w in content[i:i + len(letters)]) == letters
                   for i in range(len(content) - len(letters) + 1))
    return False


def _direction(words: set[str]) -> set[str]:
    return ({"up"} if words & _UP else set()) | ({"down"} if words & _DOWN else set())


def _subject_words(subject: str | None) -> frozenset[str]:
    return frozenset(w for w in _words(subject or "") if w not in _STOP)


# ------------------------------------------------------------------ claim units (Markdown-aware)
# Memo sections are Markdown: headings, bullets, bold labels, often without full stops. Each bullet
# or sentence is one claim; headings, rules and blank lines are not claims. Markers go in place,
# so the section keeps its layout (before 2026-11-19 a whole bullet list was one "sentence" and
# the annotated text was re-joined with spaces — found by the live grounding evaluation).
_HEADING = re.compile(r"^\s{0,3}#{1,6}\s")
_RULE_LINE = re.compile(r"^\s*(?:-{3,}|\*{3,}|_{3,})\s*$")
_LIST_PREFIX = re.compile(r"^\s*(?:[-*+\u2022]|\d+[.)])\s+")
# A sentence ends at . ! ? before whitespace — but not after an abbreviation ("U.S.", "e.g.",
# "Inc.", "vs."): "operates in two U.S. states" was split in two (live evaluation, 2026-11-19).
# Only DOTTED single letters count ("U.S."): a first version blocked any one-letter word, so
# "... the Series A." no longer ended a sentence (caught by the eval gate's golden check).
_SENTENCE_SPAN = re.compile(r"\S.*?(?:(?<![A-Za-z]\.[A-Za-z])(?<!\be\.g)(?<!\bi\.e)(?<!\bInc)(?<!\bvs)(?<!\bapprox)"
                            r"(?<!\bNo)(?<!\bSt)(?<!\bMr)(?<!\bMs)(?<!\bDr)[.!?](?=\s|$)|$)")
_EMPHASIS = re.compile(r"\*\*|__|`|(?<!\w)\*(?!\s)|(?<!\s)\*(?!\w)")


def _clean(fragment: str) -> str:
    return re.sub(r"\s+", " ", _EMPHASIS.sub("", fragment.replace("|", " "))).strip()


_BOLD_LINE = re.compile(r"^\s*(?:[-*+]\s+)?(?:\*\*|__)[^*_]{1,120}(?:\*\*|__)\s*:?\s*$")


def _is_heading_like(body: str, text: str, line_end: int) -> bool:
    """Bold-only lines ("**Customer Concentration**"), short title lines without a verb-like
    ending ("Key Flags:"), and Markdown table header rows (the row before a |---| separator)."""
    if _BOLD_LINE.match(body):
        return True
    stripped = _clean(body).rstrip(":")
    if body.rstrip().endswith(":") and len(stripped.split()) <= 8 and not re.search(r"\d", stripped):
        return True
    if body.lstrip().startswith("|"):
        following = text[line_end:].split("\n", 1)[0]
        return bool(re.fullmatch(r"\s*\|?[\s|:-]+\|?\s*", following)) and "-" in following
    return False


def claim_units(text: str) -> list[tuple[int, str]]:
    """(end offset in ``text``, cleaned claim) for every bullet/sentence that can carry a claim."""
    units: list[tuple[int, str]] = []
    position = 0
    for line in text.splitlines(keepends=True):
        body = line.rstrip("\r\n")
        line_start, position = position, position + len(line)
        if not body.strip() or _HEADING.match(body) or _RULE_LINE.match(body) \
                or re.fullmatch(r"[\s|:-]+", body):
            continue
        if _is_heading_like(body, text, position):
            continue
        prefix = _LIST_PREFIX.match(body)
        offset = prefix.end() if prefix else 0
        for m in _SENTENCE_SPAN.finditer(body[offset:]):
            cleaned = _clean(m.group(0))
            if re.search(r"[A-Za-z0-9]", cleaned):
                end = line_start + offset + m.end()
                while end > line_start and text[end - 1] in " \t":
                    end -= 1
                units.append((end, cleaned))
    return units


@dataclass
class _Evidence:
    chunks: list[dict]          # one chunk, or two when the claim combines facts from both
    coverage: float
    reason: str | None          # None = stage 1 passed; else the first failing check

    @property
    def text(self) -> str:
        return "\n".join(c.get("text", "") or "" for c in self.chunks)


class CitationBuilder:
    """Attaches source citations to claim-like sentences in a memo section."""

    def __init__(self, match_threshold: float = 0.6) -> None:
        # Word coverage needed for a citation in the deterministic mode (no verifier); measured on
        # the golden set (tools/eval/grounding_eval.py --stage1).
        self._threshold = match_threshold

    # ------------------------------------------------------------------ stage 1
    def _check(self, sentence: str, chunks: list[dict], subject: frozenset[str] = frozenset(),
               threshold: float | None = None) -> _Evidence:
        """Stage 1 against one chunk (or a pair). ``subject``: words of the memo's company name;
        the context was retrieved for that company, so "the company" may support "Helios Grid ..."."""
        threshold = self._threshold if threshold is None else threshold
        chunk_text = "\n".join(c.get("text", "") or "" for c in chunks)
        s_content = _content(sentence, subject)
        chunk_word_list = _words(chunk_text)
        c_words = set(chunk_word_list)
        c_content = {_stem(w) for w in c_words}
        coverage = len(s_content & c_content) / len(s_content) if s_content else 0.0
        if coverage < threshold:
            return _Evidence(chunks, coverage, "low_overlap")
        chunk_numbers = _numbers(chunk_text)
        if not all(_has_number(chunk_numbers, n) for n in _numbers(sentence)):
            return _Evidence(chunks, coverage, "number_mismatch")
        if not all(_name_in(n, chunk_word_list, c_words) for n in _names(sentence)
                   if n.lower() not in subject):
            return _Evidence(chunks, coverage, "name_mismatch")
        # polarity and direction against the chunk sentence that matches best
        best = max(_split_sentences(chunk_text) or [chunk_text],
                   key=lambda cs: len(s_content & _content(cs)))
        s_words, b_words = set(_words(sentence)), set(_words(best))
        if bool(s_words & _NEGATIONS) != bool(b_words & _NEGATIONS):
            return _Evidence(chunks, coverage, "negation_mismatch")
        s_dir, b_dir = _direction(s_words), _direction(b_words)
        if s_dir and b_dir and not s_dir & b_dir:
            return _Evidence(chunks, coverage, "direction_mismatch")
        return _Evidence(chunks, coverage, None)

    def _best_support(self, sentence: str, rag_chunks: list[dict], subject: frozenset[str] = frozenset(),
                      threshold: float | None = None) -> _Evidence | None:
        """Best single chunk; failing that, the best PAIR among the 6 closest chunks (a claim that
        combines two facts, e.g. founding year + round). Pairs are cited as two sources."""
        checked = [self._check(sentence, [chunk], subject, threshold) for chunk in rag_chunks]
        passing = [e for e in checked if e.reason is None]
        if passing:
            return max(passing, key=lambda e: e.coverage)
        near = sorted(checked, key=lambda e: e.coverage, reverse=True)[:6]
        pairs = [self._check(sentence, a.chunks + b.chunks, subject, threshold)
                 for i, a in enumerate(near) for b in near[i + 1:]]
        passing = [e for e in pairs if e.reason is None]
        return max(passing, key=lambda e: e.coverage) if passing else None

    def _verified_support(self, claims: list[str], rag_chunks: list[dict], subject: frozenset[str],
                          verifier: Verifier) -> tuple[list["_Evidence | None"], list[bool]]:
        """Production path: hard number rule, then the verifier (batched) for EVERY other claim.

        Measured on live memo sections (2026-11-19): a regex pre-filter let background facts with
        no number or name ("battery technology is evolving rapidly") through unlabelled, and a
        hard "unknown name" rule labelled hypotheticals and acronyms (ERCOT, BESS) — so only the
        number rule is deterministic; fact/opinion and support are the verifier's decision."""
        from app.core.grounding_verifier import Claim

        all_numbers = _numbers("\n".join(c.get("text", "") or "" for c in rag_chunks))
        by_id = {str(c.get("chunk_id", i)): c for i, c in enumerate(rag_chunks)}
        support: list[_Evidence | None] = [None] * len(claims)
        facts = [False] * len(claims)
        pending: list[tuple[int, Claim]] = []
        for i, claim in enumerate(claims):
            if not all(_has_number(all_numbers, n) for n in _numbers(claim)):
                facts[i] = True                    # a number no source states: computed or invented
                continue
            content = _content(claim, subject)
            ranked = sorted(by_id.items(), key=lambda kv: len(content & {_stem(w) for w in _words(kv[1].get("text", "") or "")}),
                            reverse=True)
            pending.append((i, Claim(text=claim, candidates=tuple(cid for cid, _ in ranked[:4]))))
        if pending:
            used = sorted({cid for _, c in pending for cid in c.candidates})
            judgements = verifier([c for _, c in pending], {cid: by_id[cid].get("text", "") or "" for cid in used})
            if len(judgements) != len(pending):
                raise ValueError("grounding verifier returned a verdict count that does not match the claims")
            for (i, claim), judgement in zip(pending, judgements):
                facts[i] = judgement.kind == "fact"
                if judgement.supported:
                    support[i] = _Evidence([by_id[cid] for cid in judgement.evidence], 1.0, None)
            logger.info("grounding_verified", claims=len(pending),
                        supported=sum(1 for j in judgements if j.supported),
                        opinions=sum(1 for j in judgements if j.kind == "opinion"))
        return support, facts

    # ------------------------------------------------------------------ public API
    def attach_citations(self, section_text: str, rag_chunks: list[dict]) -> tuple[str, list[MemoCitation]]:
        """Citations for sentences a chunk supports (stage 1 only, no labels).

        Returns (annotated_text, citations); annotated_text has [N] markers on cited sentences.
        """
        if not rag_chunks:
            return section_text, []
        annotated, citations, _ = self._annotate(section_text, rag_chunks, label_unsupported=False,
                                                 verifier=None, subject=None)
        return annotated, citations

    def ground(self, section_text: str, rag_chunks: list[dict], verifier: Verifier | None = None,
               subject: str | None = None) -> tuple[str, list[MemoCitation], list[str]]:
        """Citations plus the grounding rule (F02-NR-05, T09).

        Every deal-fact sentence must be supported by one chunk (all chunks are the caller's
        tenant's: fetched with the caller's token and tenant-checked by the guard). With a
        ``verifier`` (production), stage-1 matches of deal facts are also model-verified.
        Unsupported deal facts are labelled ``[unsupported]`` and returned, so they are never
        presented as supported. Returns (annotated_text, citations, unsupported_sentences).
        """
        return self._annotate(section_text, rag_chunks, label_unsupported=True, verifier=verifier,
                              subject=subject)

    def explain(self, sentence: str, rag_chunks: list[dict], subject: str | None = None) -> str | None:
        """Stage-1 reason a sentence is not supported (None if it is) — for evaluation reports."""
        words = _subject_words(subject)
        if self._best_support(sentence, rag_chunks, words):
            return None
        reasons = [self._check(sentence, [c], words).reason for c in rag_chunks]
        order = ["negation_mismatch", "direction_mismatch", "name_mismatch", "number_mismatch", "low_overlap"]
        return next((r for r in order if r in reasons), "no_evidence")

    def _annotate(self, section_text: str, rag_chunks: list[dict], *, label_unsupported: bool,
                  verifier: Verifier | None, subject: str | None) -> tuple[str, list[MemoCitation], list[str]]:
        units = claim_units(section_text)
        claims = [clean for _, clean in units]
        words = _subject_words(subject)
        if verifier is not None and rag_chunks:
            support, facts = self._verified_support(claims, rag_chunks, words, verifier)
        else:
            support = [self._best_support(c, rag_chunks, words) if rag_chunks else None for c in claims]
            facts = [is_deal_fact(c) for c in claims]

        citations: list[MemoCitation] = []
        unsupported: list[str] = []
        markers: list[tuple[int, str]] = []          # (insert position, marker) — layout is kept
        for (end, claim), evidence, is_fact in zip(units, support, facts):
            if evidence is not None:
                numbers = []
                for chunk in evidence.chunks:
                    citations.append(MemoCitation(
                        claim=claim,
                        source_document=chunk.get("document_name", "unknown"),
                        source_chunk_id=chunk.get("chunk_id", ""),
                        page_number=chunk.get("page_number"),
                        confidence=round(evidence.coverage, 3),
                        source_document_id=chunk.get("document_id"),
                    ))
                    numbers.append(f"[{len(citations)}]")
                markers.append((end, " " + "".join(numbers)))
            elif label_unsupported and is_fact:
                unsupported.append(claim)
                markers.append((end, f" {UNSUPPORTED_MARK}"))

        annotated = section_text
        for position, marker in reversed(markers):
            annotated = annotated[:position] + marker + annotated[position:]
        return annotated, citations, unsupported

    @staticmethod
    def citation_to_dict(citation: MemoCitation) -> dict:
        """Convert a MemoCitation to a JSON-serializable dict."""
        return asdict(citation)
