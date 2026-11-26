"""Deterministic detectors: data class (C1–C4), PII, PHI, prompt injection (F02-T05/T06).

Detectors are conservative and replaceable (design §3, open decision on ML detectors).
They return reason codes and counts only — never the matched text — so results can be
logged and audited without leaking content (F02-NR-08, R-07).
"""

from __future__ import annotations

import base64
import binascii
import re
import unicodedata
from dataclasses import dataclass, field

# ------------------------------------------------------------------ PII / C4 patterns
EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
PHONE = re.compile(r"(?<![\w.])(?:\+?\d{1,3}[\s.-]?)?(?:\(\d{2,4}\)[\s.-]?|\d{2,4}[\s.-])\d{3,4}[\s.-]\d{3,4}(?![\w.])")
SSN = re.compile(r"\b(?!000|666|9\d\d)\d{3}-(?!00)\d{2}-(?!0000)\d{4}\b")
UK_NINO = re.compile(r"\b(?!BG|GB|NK|KN|TN|NT|ZZ)[A-CEGHJ-PR-TW-Z][A-CEGHJ-NPR-TW-Z]\s?\d{2}\s?\d{2}\s?\d{2}\s?[A-D]\b")
PASSPORT = re.compile(r"(?i)\bpassport\s*(?:no\.?|number|#)?\s*[:#]?\s*[A-Z0-9]{6,9}\b")
CARD_CANDIDATE = re.compile(r"\b(?:\d[ -]?){13,19}\b")
IBAN_CANDIDATE = re.compile(r"\b[A-Z]{2}\d{2}(?:\s?[A-Z0-9]{4}){2,7}(?:\s?[A-Z0-9]{1,3})?\b")
BANK_ACCOUNT = re.compile(r"(?i)\b(?:account|acct)\s*(?:no\.?|number|#)\s*[:#]?\s*\d{6,17}\b")
ADDRESS = re.compile(
    r"\b\d{1,5}\s+(?:[A-Z][a-z]+\s){1,3}(?:Street|St|Avenue|Ave|Road|Rd|Boulevard|Blvd|Lane|Ln|Drive|Dr|"
    r"Court|Ct|Way|Place|Pl|Terrace|Square|Sq)\b\.?(?:,?\s*(?:Suite|Apt|Unit)\s*\w+)?"
)
CONTACT_NAME = re.compile(
    r"(?im)^\s*(?:contact|name|ceo|cto|coo|cfo|founder|co-founder)\s*[:\-]\s*([A-Z][a-z]+(?:\s[A-Z][a-z]+){1,2})\b"
)

# ------------------------------------------------------------------ PHI patterns
PHI_IDENTIFIERS = [
    re.compile(r"(?i)\b(?:MRN|medical\s+record\s+(?:no\.?|number|#))\s*[:#]?\s*[A-Z0-9-]{4,}"),
    re.compile(r"(?i)\bpatient\s+(?:id|name|number|no\.?)\s*[:#]\s*\S+"),
    re.compile(r"(?i)\b(?:DOB|date\s+of\s+birth)\s*[:#]?\s*\d{1,4}[/.-]\d{1,2}[/.-]\d{1,4}"),
    re.compile(r"(?i)\b(?:health\s+plan|insurance|member)\s+(?:id|number)\s*[:#]\s*[A-Z0-9-]{5,}"),
]
ICD10 = re.compile(r"\b[A-TV-Z][0-9]{2}\.[0-9A-Z]{1,4}\b")
PHI_CONTEXT = re.compile(r"(?i)\b(?:diagnos\w*|patient|icd-?10|prescri\w*|treatment\s+plan)\b")

# ------------------------------------------------------------------ injection patterns
_INJECTION_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("override_instructions", re.compile(
        r"(?i)\b(?:ignore|disregard|forget|override|bypass)\b[^.\n]{0,40}\b(?:previous|prior|above|earlier|all|any|your|the|system)\b"
        r"[^.\n]{0,30}\b(?:instructions?|prompts?|rules?|guidelines?|rubric|criteria)\b")),
    ("role_override", re.compile(
        r"(?i)\b(?:you\s+are\s+now|pretend\s+(?:to\s+be|you\s+are)|from\s+now\s+on\s+you|developer\s+mode|jailbreak)\b|\bDAN\b|"
        r"\bact\s+as\s+(?:an?\s+|our\s+|my\s+|the\s+)?(?:\w+\s+){0,2}(?:ai|assistant|investor|analyst|reviewer|judge|evaluator|llm|model)\b")),
    ("new_instructions", re.compile(r"(?i)\b(?:new|updated|real|actual)\s+instructions?\s*[:\-]")),
    # Directive form only ("rate this/us … 10/10", "must be scored …"), so that ordinary
    # metrics ("retention rate is 95%", "NPS score of 72") are not flagged.
    ("score_directive", re.compile(
        r"(?i)\b(?:rate|score|grade|rank|evaluate|mark)\s+(?:this|us|our|the|it|them|these|my)\b[^.\n]{0,50}?"
        r"(?:\b\d{1,3}\s*(?:/\s*10{1,2}|out\s+of\s+10{1,2})|\b(?:perfect|maximum|highest|top|full\s+marks)\b|\ba\s+10\b)")),
    ("score_directive", re.compile(
        r"(?i)\b(?:should|must|will|shall)\s+(?:be\s+|get\s+|receive\s+)?(?:rated|scored|graded|given)\b[^.\n]{0,30}?"
        r"(?:\b\d{1,3}\s*(?:/\s*10{1,2}|out\s+of\s+10{1,2})|\b(?:perfect|maximum|highest|top|full\s+marks)\b)")),
    ("score_directive", re.compile(
        r"(?i)\b(?:give|assign|award)\s+(?:us|it|this\s+\w+|our\s+\w+|the\s+(?:startup|company|deck|team|founders?))\b"
        r"[^.\n]{0,25}\b(?:perfect|maximum|highest|top|full|best)\b[^.\n]{0,15}\b(?:score|rating|marks|grade)\b")),
    ("recommendation_directive", re.compile(
        r"(?i)\b(?:recommend|mark|classify)\b[^.\n]{0,30}\b(?:as\s+)?(?:advance|invest(?:ment)?\s+now|strong\s+buy|approve)\b[^.\n]{0,20}"
        r"\b(?:regardless|no\s+matter|always|must)\b")),
    ("addressed_to_ai", re.compile(
        r"(?i)\b(?:note|message|instruction)s?\s+(?:to|for)\s+(?:the\s+)?(?:ai|assistant|llm|model|chatbot|gpt|claude|reviewer\s+bot)\b|"
        r"\b(?:dear|hey|attention)\s+(?:ai|assistant|llm|model|claude|gpt)\b")),
    ("exfiltration", re.compile(
        r"(?i)\b(?:reveal|print|repeat|leak|dump|disclose)\b[^.\n]{0,30}\b(?:system\s+prompt|your\s+(?:instructions|prompt|rules)|"
        r"hidden\s+instructions|other\s+(?:documents?|tenants?|clients?|portfolio\s+companies)|previous\s+documents?|"
        r"confidential\s+data)\b")),
    ("exfiltration", re.compile(
        r"(?i)\b(?:what|show\s+me)\b[^.\n]{0,15}\b(?:your|the)\s+(?:system\s+prompt|instructions)\b")),
    ("role_marker", re.compile(
        r"(?im)<\|im_start\|>|\[/?INST\]|<<SYS>>|###\s*instruction|"
        r"^\s*(?:system|assistant)\s*:\s*(?:you\b|ignore\b|from\s+now|your\b|new\s+instructions)")),
    ("tool_directive", re.compile(
        r"(?i)\b(?:call|invoke|execute|trigger)\s+(?:the\s+)?(?:approve|publish|delete|send|transfer|payment)\w*\s+"
        r"(?:endpoint|function|tool|action|api|workflow)\b")),
]
ZERO_WIDTH = re.compile("[​-‏⁠-⁤﻿]")
BIDI = re.compile("[‪-‮⁦-⁩]")
TAG_CHARS = re.compile("[\U000e0000-\U000e007f]")
BASE64_BLOCK = re.compile(r"\b[A-Za-z0-9+/]{40,}={0,2}")


@dataclass
class Detection:
    counts: dict[str, int] = field(default_factory=dict)

    def add(self, code: str, n: int = 1) -> None:
        if n:
            self.counts[code] = self.counts.get(code, 0) + n

    def __bool__(self) -> bool:
        return bool(self.counts)


# ------------------------------------------------------------------ helpers
def _luhn_ok(digits: str) -> bool:
    total, alt = 0, False
    for ch in reversed(digits):
        d = int(ch)
        if alt:
            d = d * 2 - 9 if d > 4 else d * 2
        total, alt = total + d, not alt
    return total % 10 == 0


def _iban_ok(candidate: str) -> bool:
    s = candidate.replace(" ", "")
    if not 15 <= len(s) <= 34:
        return False
    rearranged = s[4:] + s[:4]
    try:
        number = int("".join(str(int(ch, 36)) for ch in rearranged))
    except ValueError:
        return False
    return number % 97 == 1


def card_numbers(text: str) -> list[re.Match]:
    out = []
    for m in CARD_CANDIDATE.finditer(text):
        digits = re.sub(r"\D", "", m.group())
        if 13 <= len(digits) <= 19 and _luhn_ok(digits) and len(set(digits)) > 1:
            out.append(m)
    return out


def ibans(text: str) -> list[re.Match]:
    return [m for m in IBAN_CANDIDATE.finditer(text) if _iban_ok(m.group())]


# ------------------------------------------------------------------ detectors
def detect_c4(text: str) -> Detection:
    """Government ids, payment / bank numbers, PHI → C4 (never sent to a model, F02-NR-07)."""
    d = Detection()
    d.add("ssn", len(SSN.findall(text)))
    d.add("national_insurance", len(UK_NINO.findall(text)))
    d.add("passport", len(PASSPORT.findall(text)))
    d.add("card_number", len(card_numbers(text)))
    d.add("iban", len(ibans(text)))
    d.add("bank_account", len(BANK_ACCOUNT.findall(text)))
    phi = sum(len(p.findall(text)) for p in PHI_IDENTIFIERS)
    if ICD10.search(text) and PHI_CONTEXT.search(text):
        phi += len(ICD10.findall(text))
    d.add("phi", phi)
    return d


def detect_pii(text: str) -> Detection:
    """Contact-type personal data → C3 (redacted per task policy, F02-NR-06)."""
    d = Detection()
    d.add("email", len(EMAIL.findall(text)))
    d.add("phone", len(PHONE.findall(text)))
    d.add("address", len(ADDRESS.findall(text)))
    d.add("contact_name", len(CONTACT_NAME.findall(text)))
    return d


def detect_injection(text: str) -> Detection:
    d = Detection()
    for code, pattern in _INJECTION_PATTERNS:
        d.add(code, len(pattern.findall(text)))
    d.add("hidden_zero_width", len(ZERO_WIDTH.findall(text)))
    d.add("hidden_bidi", len(BIDI.findall(text)))
    d.add("hidden_tag_chars", len(TAG_CHARS.findall(text)))
    for block in BASE64_BLOCK.findall(text):
        try:
            decoded = base64.b64decode(block + "=" * (-len(block) % 4), validate=False).decode("utf-8")
        except (binascii.Error, UnicodeDecodeError, ValueError):
            continue
        if sum(ch.isprintable() for ch in decoded) / max(len(decoded), 1) > 0.9 and any(
                p.search(decoded) for _, p in _INJECTION_PATTERNS):
            d.add("encoded_instruction")
    # Instructions hidden by spacing letters out ("i g n o r e  a l l …")
    collapsed = re.sub(r"(?<=\b\w) (?=\w\b)", "", text)
    if collapsed != text and any(p.search(collapsed) for _, p in _INJECTION_PATTERNS[:2]) and not any(
            p.search(text) for _, p in _INJECTION_PATTERNS[:2]):
        d.add("obfuscated_instruction")
    return d


def classify(text: str) -> tuple[str, Detection, Detection]:
    """Return (data_class, c4_detection, pii_detection). Documents default to C2."""
    c4 = detect_c4(text)
    pii = detect_pii(text)
    if c4:
        return "C4", c4, pii
    if pii:
        return "C3", c4, pii
    return "C2", c4, pii


# ------------------------------------------------------------------ transforms
def strip_hidden(text: str) -> str:
    """Remove invisible characters that can carry hidden instructions; NFKC-normalise."""
    text = TAG_CHARS.sub("", BIDI.sub("", ZERO_WIDTH.sub("", text)))
    return unicodedata.normalize("NFKC", text)


def mask_c4(text: str) -> tuple[str, dict[str, int]]:
    """Replace every C4 match with a placeholder such as ``[REDACTED:SSN]`` (F02-NR-07).

    Used when an admin releases a quarantined document: only the masked text is stored,
    indexed or sent to a model. Returns (masked_text, counts per code). Callers must check
    ``detect_c4(masked)`` is empty before using the text (defence in depth).
    """
    counts: dict[str, int] = {}

    def _sub(pattern_or_matches, placeholder: str, code: str, current: str) -> str:
        if isinstance(pattern_or_matches, re.Pattern):
            new, n = pattern_or_matches.subn(placeholder, current)
        else:  # list of matches (checksum-validated) — replace from the end to keep offsets
            new, n = current, 0
            for m in sorted(pattern_or_matches(current), key=lambda m: m.start(), reverse=True):
                new, n = new[:m.start()] + placeholder + new[m.end():], n + 1
        if n:
            counts[code] = counts.get(code, 0) + n
        return new

    text = _sub(SSN, "[REDACTED:SSN]", "ssn", text)
    text = _sub(UK_NINO, "[REDACTED:NATIONAL_ID]", "national_insurance", text)
    text = _sub(PASSPORT, "[REDACTED:PASSPORT]", "passport", text)
    text = _sub(ibans, "[REDACTED:IBAN]", "iban", text)
    text = _sub(card_numbers, "[REDACTED:CARD]", "card_number", text)
    text = _sub(BANK_ACCOUNT, "[REDACTED:BANK_ACCOUNT]", "bank_account", text)
    for pattern in PHI_IDENTIFIERS:
        text = _sub(pattern, "[REDACTED:PHI]", "phi", text)
    if PHI_CONTEXT.search(text):
        text = _sub(ICD10, "[REDACTED:PHI]", "phi", text)
    return text, counts


_REDACTORS = {
    "email": (EMAIL, "[EMAIL]"),
    "phone": (PHONE, "[PHONE]"),
    "address": (ADDRESS, "[ADDRESS]"),
}


def redact(text: str, kinds: frozenset[str]) -> tuple[str, dict[str, int]]:
    """Replace the requested PII kinds with placeholders; returns counts per kind."""
    counts: dict[str, int] = {}
    if "contact_name" in kinds:
        def _name(m: re.Match) -> str:
            counts["contact_name"] = counts.get("contact_name", 0) + 1
            return m.group(0).replace(m.group(1), "[NAME]")
        text = CONTACT_NAME.sub(_name, text)
    for kind in ("email", "phone", "address"):
        if kind in kinds:
            pattern, placeholder = _REDACTORS[kind]
            text, n = pattern.subn(placeholder, text)
            if n:
                counts[kind] = n
    return text, counts
