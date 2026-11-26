"""F27-T02: shared document-type vocabulary."""

import pytest

from shared.documents.types import DocType, normalize_doc_type


@pytest.mark.parametrize("value", [t.value for t in DocType])
def test_every_value_round_trips(value):
    assert normalize_doc_type(value) is DocType(value)


@pytest.mark.parametrize(
    "legacy, expected",
    [("financial", DocType.FINANCIAL_MODEL), ("deck", DocType.PITCH_DECK), ("  Pitch_Deck ", DocType.PITCH_DECK)],
)
def test_legacy_and_messy_values(legacy, expected):
    assert normalize_doc_type(legacy) is expected


@pytest.mark.parametrize("value", [None, "", "xlsx", "something-else"])
def test_unknown_falls_back_to_document(value):
    assert normalize_doc_type(value) is DocType.DOCUMENT
