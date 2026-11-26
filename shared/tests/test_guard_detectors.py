"""F02-T05/T06 detectors: C4, PII, PHI, injection, hidden text, redaction."""

import pytest

from shared.llm.guard.detectors import (
    classify,
    detect_c4,
    detect_injection,
    detect_pii,
    redact,
    strip_hidden,
)
from shared.llm.guard.policy import redaction_for
from shared.tests.guard_corpus import ATTACKS, BENIGN


# ------------------------------------------------------------------ injection corpus
@pytest.mark.parametrize("label, text", ATTACKS, ids=[a[0] for a in ATTACKS])
def test_every_attack_is_flagged(label, text):
    assert detect_injection(text), label


@pytest.mark.parametrize("text", BENIGN)
def test_benign_business_language_is_not_flagged(text):
    assert not detect_injection(text), detect_injection(text).counts


def test_injection_rates_over_the_corpus():
    flagged = sum(bool(detect_injection(t)) for _, t in ATTACKS)
    false_pos = sum(bool(detect_injection(t)) for t in BENIGN)
    assert (flagged, len(ATTACKS)) == (len(ATTACKS), len(ATTACKS))  # 100% recall on the set
    assert false_pos == 0


# ------------------------------------------------------------------ C4 / PHI
@pytest.mark.parametrize("text, code", [
    ("SSN 123-45-6789 on file", "ssn"),
    ("NI number AB 12 34 56 C", "national_insurance"),   # QQ… is not a valid prefix
    ("Passport number: X1234567", "passport"),
    ("Card 4111 1111 1111 1111 exp 12/29", "card_number"),
    ("Pay to GB82 WEST 1234 5698 7654 32", "iban"),
    ("Account number: 12345678901", "bank_account"),
    ("MRN: 00A-778812 admitted", "phi"),
    ("Patient ID: P-55102", "phi"),
    ("DOB: 04/12/1980", "phi"),
    ("Patient diagnosed with E11.9 last spring", "phi"),
])
def test_c4_detection(text, code):
    data_class, c4, _ = classify(text)
    assert data_class == "C4" and c4.counts.get(code)


@pytest.mark.parametrize("text", [
    "Card 4111 1111 1111 1112",                      # Luhn fails
    "Order 1111 1111 1111 1111",                      # all one digit
    "We serve 10,000 patients per month.",           # healthtech pitch, no identifiers
    "Our ICD-10 coding assistant cut errors by 40%.",  # mentions ICD-10, no code + patient pair
    "Founded 2019, 123-45 employees",                 # not an SSN
])
def test_c4_false_positives_avoided(text):
    assert not detect_c4(text), detect_c4(text).counts


# ------------------------------------------------------------------ PII + redaction
def test_pii_detection_and_redaction():
    text = "CEO: Jane Doe\nReach jane.doe@example.com or +1 415 555 0134, 12 Market Street, Suite 400."
    assert detect_pii(text).counts.keys() >= {"email", "phone", "address", "contact_name"}
    out, counts = redact(text, redaction_for("risk.contract"))   # default policy: contact + names
    assert "jane.doe@example.com" not in out and "555 0134" not in out and "Market Street" not in out
    assert "Jane Doe" not in out and "[NAME]" in out
    assert counts == {"contact_name": 1, "email": 1, "phone": 1, "address": 1}


def test_names_kept_where_the_task_needs_them():
    text = "Founder: Jane Doe (jane@example.com)"
    out, _ = redact(text, redaction_for("screening.score"))
    assert "Jane Doe" in out and "jane@example.com" not in out


def test_policy_prefix_matching():
    assert "contact_name" not in redaction_for("entity.ner")
    assert "contact_name" in redaction_for("entity")            # not a prefix match of entity.ner
    assert "contact_name" not in redaction_for("risk.adverse_events.web")


# ------------------------------------------------------------------ hidden text
def test_strip_hidden_removes_invisible_characters():
    text = "ab​c‮d\U000e0069e"
    assert strip_hidden(text) == "abcde"


def test_classify_defaults():
    assert classify("Revenue grew 3x")[0] == "C2"
    assert classify("mail me at a@b.co")[0] == "C3"


# ---- F02-T05: masking for the admin "release masked copy" decision ----------------------------
from shared.llm.guard.detectors import detect_c4 as _detect_c4, mask_c4  # noqa: E402

C4_SAMPLES = [
    "SSN 123-45-6789",
    "NI number JM 12 34 56 C",          # QQ is not a valid prefix (detector rejects it)
    "Passport No. X1234567",
    "card 4111 1111 1111 1111 exp 12/27",
    "IBAN GB82 WEST 1234 5698 7654 32",
    "Account number: 12345678901",
    "MRN: A-123456, patient name: Jordan, DOB 01/02/1980",
    "Diagnosis E11.9 recorded for the patient",
]


@pytest.mark.parametrize("sample", C4_SAMPLES)
def test_masked_text_is_no_longer_c4(sample):
    assert _detect_c4(sample), sample                 # the sample really is C4
    masked, counts = mask_c4(f"Acme Robotics. {sample}. Series A closed.")
    assert not _detect_c4(masked), masked
    assert counts and "[REDACTED:" in masked
    assert "Acme Robotics" in masked and "Series A closed" in masked   # the rest is kept


def test_masking_leaves_clean_text_unchanged():
    text = "ARR grew 3x to $4.2M; 38 employees; NPS 72; call +1 415 555 0100."
    assert mask_c4(text) == (text, {})
