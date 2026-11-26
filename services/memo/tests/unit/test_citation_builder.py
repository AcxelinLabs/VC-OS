"""Unit tests for the CitationBuilder."""
from __future__ import annotations

import pytest

from app.core.citation_builder import CitationBuilder, MemoCitation


@pytest.fixture
def builder() -> CitationBuilder:
    return CitationBuilder(match_threshold=0.3)


@pytest.fixture
def sample_chunks() -> list[dict]:
    return [
        {
            "text": "TestCo has achieved 100k monthly active users and $1M ARR in 2024.",
            "document_name": "pitch_deck.pdf",
            "chunk_id": "chunk_001",
            "page_number": 5,
        },
        {
            "text": "The total addressable market for enterprise SaaS is estimated at $500B globally.",
            "document_name": "market_report.pdf",
            "chunk_id": "chunk_002",
            "page_number": 12,
        },
        {
            "text": "The founding team has 15 years of combined experience in fintech.",
            "document_name": "team_bio.pdf",
            "chunk_id": "chunk_003",
            "page_number": None,
        },
    ]


class TestCitationBuilder:
    """Tests for CitationBuilder.attach_citations."""

    def test_attach_citations_finds_matching_chunks(
        self, builder: CitationBuilder, sample_chunks: list[dict]
    ) -> None:
        """Should find matching chunks for sentences that overlap with evidence."""
        section_text = (
            "TestCo has achieved 100k monthly active users and significant ARR growth. "
            "The market for enterprise SaaS is large and growing."
        )
        _, citations = builder.attach_citations(section_text, sample_chunks)
        assert len(citations) > 0
        # At least one citation should reference a known source
        source_docs = {c.source_document for c in citations}
        assert source_docs & {"pitch_deck.pdf", "market_report.pdf"}

    def test_attach_citations_adds_markers_to_text(
        self, builder: CitationBuilder, sample_chunks: list[dict]
    ) -> None:
        """Annotated text should contain [N] markers for cited sentences."""
        section_text = (
            "TestCo has achieved 100k monthly active users and significant ARR growth. "
            "This is a completely unrelated sentence about weather patterns."
        )
        annotated_text, citations = builder.attach_citations(
            section_text, sample_chunks
        )
        if citations:
            assert "[1]" in annotated_text

    def test_attach_citations_returns_empty_when_no_matches(
        self, builder: CitationBuilder
    ) -> None:
        """When there are no RAG chunks, citations list should be empty."""
        section_text = "This is some generic text about investing."
        annotated_text, citations = builder.attach_citations(section_text, [])
        assert citations == []
        assert annotated_text == section_text

    def test_citation_has_source_document_field(
        self, builder: CitationBuilder, sample_chunks: list[dict]
    ) -> None:
        """Each MemoCitation should have a source_document field."""
        section_text = (
            "TestCo has achieved 100k monthly active users and $1M ARR in 2024."
        )
        _, citations = builder.attach_citations(section_text, sample_chunks)
        assert len(citations) > 0
        for citation in citations:
            assert isinstance(citation, MemoCitation)
            assert citation.source_document is not None
            assert len(citation.source_document) > 0


# ------------------------------------------------------------------ grounding (F02-NR-05, T09)
# Golden set: (sentence, supported_by_sample_chunks, is_a_deal_fact)
GOLDEN = [
    ("TestCo has achieved 100k monthly active users and $1M ARR in 2024.", True, True),
    ("The total addressable market for enterprise SaaS is estimated at $500B globally.", True, True),
    ("The founding team has 15 years of combined experience in fintech.", True, True),
    ("TestCo raised a $20M Series B led by a top-tier fund last month.", False, True),
    ("Churn fell to 1% after the pricing change.", False, True),
    ("Gross margin is 85%.", False, True),
    ("We believe the opportunity is compelling.", False, False),
    ("Overall, the picture is mixed.", False, False),
]


class TestGrounding:
    def test_golden_set_no_uncited_fact_is_presented_as_supported(self, builder, sample_chunks):
        text = " ".join(s for s, _, _ in GOLDEN)
        annotated, citations, unsupported = builder.ground(text, sample_chunks)
        cited = {c.claim for c in citations}
        for sentence, supported, fact in GOLDEN:
            if supported:
                assert sentence in cited, sentence
            elif fact:
                assert sentence in unsupported, sentence
                assert f"{sentence} [unsupported]" in annotated
            else:
                assert sentence not in unsupported and f"{sentence} [unsupported]" not in annotated
        assert len(unsupported) == 3  # the three uncited deal facts, nothing else

    def test_markers_stay_aligned_with_their_sentences(self, builder, sample_chunks):
        text = ("TestCo has achieved 100k monthly active users and $1M ARR in 2024. "
                "Gross margin is 85%. "
                "The founding team has 15 years of combined experience in fintech.")
        annotated, _, _ = builder.ground(text, sample_chunks)
        assert annotated == ("TestCo has achieved 100k monthly active users and $1M ARR in 2024. [1] "
                             "Gross margin is 85%. [unsupported] "
                             "The founding team has 15 years of combined experience in fintech. [2]")

    def test_without_evidence_every_fact_is_unsupported(self, builder):
        _, citations, unsupported = builder.ground("Revenue grew 3x. Nice team.", [])
        assert citations == [] and unsupported == ["Revenue grew 3x."]


# ------------------------------------------------------------------ claim units (live-evaluation regressions)
def test_markdown_section_keeps_layout_and_skips_headings():
    from app.core.citation_builder import claim_units

    text = ("## Traction\n\n**Customer Concentration**\n\n- **ARR:** $1M in 2024\n- Operates in two U.S. states.\n\n"
            "| Risk | Severity |\n|---|---|\n| Churn | Low |\n\nKey Flags:\n- Watch burn.")
    units = [u for _, u in claim_units(text)]
    assert units == ["ARR: $1M in 2024", "Operates in two U.S. states.", "Churn Low", "Watch burn."]
    annotated, citations, _ = CitationBuilder().ground(text, [{"text": "TestCo had $1M ARR in 2024.", "chunk_id": "c1"}])
    assert annotated.startswith("## Traction\n\n**Customer Concentration**\n\n- **ARR:** $1M in 2024 [1]\n")
    assert citations[0].source_chunk_id == "c1"


def test_sentences_end_after_a_one_letter_word_but_not_inside_dotted_abbreviations():
    from app.core.citation_builder import claim_units

    units = [u for _, u in claim_units("It raised a Series A. Revenue grew in the U.S. market. See e.g. the deck.")]
    assert units == ["It raised a Series A.", "Revenue grew in the U.S. market.", "See e.g. the deck."]


# ------------------------------------------------------------------ two-model agreement (owner decision)
def test_a_citation_needs_both_verifiers_and_doubt_is_never_shown_as_supported():
    from app.core.grounding_verifier import Judgement, combine

    fact_ok = Judgement("fact", True, ("c1",))
    fact_ok_other = Judgement("fact", True, ("c2",))
    fact_bad = Judgement("fact", False, ())
    opinion = Judgement("opinion", False, ())
    assert combine(fact_ok, Judgement("fact", True, ("c1", "c2"))) == Judgement("fact", True, ("c1",))
    assert combine(fact_ok, fact_ok_other) == Judgement("fact", True, ("c1",))   # both support: cite
    assert combine(fact_ok, fact_bad) == Judgement("fact", False, ())            # disagree: label
    assert combine(fact_bad, fact_ok) == Judgement("fact", False, ())
    assert combine(fact_ok, opinion) == Judgement("fact", False, ())             # opinion vs fact: label
    assert combine(opinion, fact_bad) == Judgement("fact", False, ())
    assert combine(opinion, opinion) == Judgement("opinion", False, ())          # only then unlabelled
