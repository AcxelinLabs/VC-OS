"""F30-NR-06/20: the fund-policy document type is reserved and never deletable."""

import pytest

from shared.documents.types import (
    RESERVED_DOC_TYPES,
    UNDELETABLE_DOC_TYPES,
    DocType,
    assignable_doc_type,
    normalize_doc_type,
)


@pytest.mark.parametrize("claimed", ["fund_policy", "FUND_POLICY", " fund_policy ", DocType.FUND_POLICY])
def test_a_classifier_or_caller_cannot_produce_the_policy_type(claimed):
    assert assignable_doc_type(claimed) is DocType.DOCUMENT


def test_ordinary_types_are_unchanged():
    assert assignable_doc_type("pitch_deck") is DocType.PITCH_DECK
    assert assignable_doc_type("financial") is DocType.FINANCIAL_MODEL
    assert assignable_doc_type("anything") is DocType.DOCUMENT


def test_stored_policy_rows_keep_their_type_and_are_undeletable():
    assert normalize_doc_type("fund_policy") is DocType.FUND_POLICY          # read path keeps the real type
    assert "fund_policy" in UNDELETABLE_DOC_TYPES and "fund_policy" in RESERVED_DOC_TYPES

