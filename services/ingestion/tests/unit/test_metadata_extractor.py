"""Unit tests for MetadataExtractor."""
from __future__ import annotations

from app.core.metadata_extractor import MetadataExtractor


class TestMetadataExtractor:
    def _get_extractor(self) -> MetadataExtractor:
        return MetadataExtractor()

    # ------------------------------------------------------------------
    # Date extraction
    # ------------------------------------------------------------------

    def test_extract_document_date_iso_format(self):
        extractor = self._get_extractor()
        text = "This report was prepared on 2024-03-15 for our investors."
        result = extractor.extract(text=text)
        assert result.document_date == "2024-03-15"

    def test_extract_document_date_natural_format(self):
        extractor = self._get_extractor()
        text = "Board Meeting Minutes — March 15, 2024"
        result = extractor.extract(text=text)
        assert result.document_date is not None
        assert "2024" in result.document_date

    def test_extract_document_date_written_month(self):
        extractor = self._get_extractor()
        text = "Financial results for January 2024 show strong growth."
        result = extractor.extract(text=text)
        assert result.document_date is not None
        assert "2024" in result.document_date

    def test_extract_document_date_us_slash_format(self):
        extractor = self._get_extractor()
        text = "Contract signed 01/15/2024 between parties."
        result = extractor.extract(text=text)
        assert result.document_date is not None
        assert "2024" in result.document_date

    def test_extract_document_date_prefers_metadata(self):
        extractor = self._get_extractor()
        text = "Some text without a date."
        raw_meta = {"CreationDate": "2023-06-10"}
        result = extractor.extract(text=text, raw_metadata=raw_meta)
        assert result.document_date == "2023-06-10"

    def test_extract_document_date_missing_returns_none(self):
        extractor = self._get_extractor()
        result = extractor.extract(text="No dates in this document at all.")
        assert result.document_date is None

    # ------------------------------------------------------------------
    # Document type classification
    # ------------------------------------------------------------------

    def test_classify_pitch_deck_by_keyword(self):
        extractor = self._get_extractor()
        text = "We are raising a Series A round. This pitch deck covers our valuation and cap table."
        result = extractor.extract(text=text)
        assert result.document_type == "pitch_deck"

    def test_classify_financial_model_by_extension(self):
        extractor = self._get_extractor()
        text = "Column headers: ARR MRR EBITDA burn rate"
        result = extractor.extract(text=text, filename="model_2024.xlsx")
        assert result.document_type == "financial_model"

    def test_classify_pptx_as_pitch_deck_by_extension(self):
        extractor = self._get_extractor()
        result = extractor.extract(text="Slide content here", filename="investor_presentation.pptx")
        assert result.document_type == "pitch_deck"

    def test_classify_legal_doc_by_keyword(self):
        extractor = self._get_extractor()
        text = "This Non-Disclosure Agreement (NDA) is entered into between the parties."
        result = extractor.extract(text=text)
        assert result.document_type == "legal"

    def test_classify_email_by_keyword(self):
        extractor = self._get_extractor()
        text = "From: alice@example.com\nTo: bob@example.com\nSubject: Q3 Update\n\nHi Bob,"
        result = extractor.extract(text=text)
        assert result.document_type == "email"

    def test_classify_report_by_keyword(self):
        extractor = self._get_extractor()
        text = "Market Research: Annual Report on the SaaS industry for 2024."
        result = extractor.extract(text=text)
        assert result.document_type == "report"

    # ------------------------------------------------------------------
    # Company name
    # ------------------------------------------------------------------

    def test_extract_company_name_from_filename(self):
        extractor = self._get_extractor()
        result = extractor.extract(text="Some generic content.", filename="acme_corp_pitch.pdf")
        assert result.company_name is not None
        assert "Acme" in result.company_name or "acme" in result.company_name.lower()

    def test_extract_company_name_from_text_pattern(self):
        extractor = self._get_extractor()
        text = "Company Name: Starlight Ventures\nFounded: 2020"
        result = extractor.extract(text=text)
        assert result.company_name is not None
        assert "Starlight" in result.company_name

    # ------------------------------------------------------------------
    # Author
    # ------------------------------------------------------------------

    def test_extract_author_from_metadata(self):
        extractor = self._get_extractor()
        raw_meta = {"Author": "Jane Smith"}
        result = extractor.extract(text="Some text", raw_metadata=raw_meta)
        assert result.author == "Jane Smith"

    def test_extract_author_missing_returns_none(self):
        extractor = self._get_extractor()
        result = extractor.extract(text="No author info here.")
        assert result.author is None
