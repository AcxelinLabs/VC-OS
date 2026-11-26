"""Unit tests for the TemplateManager."""
from __future__ import annotations

import pytest

from app.core.template_manager import TemplateManager


@pytest.fixture
def manager() -> TemplateManager:
    return TemplateManager()


class TestTemplateManager:
    """Tests for TemplateManager."""

    def test_default_template_is_full_memo(
        self, manager: TemplateManager
    ) -> None:
        """get_default_template with no args should return the full_memo template."""
        template = manager.get_default_template()
        assert template["template_type"] == "full_memo"
        assert template["name"] == "IC Memo"

    def test_ic_brief_has_4_sections(
        self, manager: TemplateManager
    ) -> None:
        """The IC Brief template should have exactly 4 sections."""
        template = manager.get_default_template("ic_brief")
        sections = manager.get_sections_for_template(template)
        assert len(sections) == 4
        assert "company_overview" in sections
        assert "recommendation" in sections

    def test_partner_note_has_4_sections(
        self, manager: TemplateManager
    ) -> None:
        """The Partner Note template should have exactly 4 sections."""
        template = manager.get_default_template("partner_note")
        sections = manager.get_sections_for_template(template)
        assert len(sections) == 4
        assert "company_overview" in sections
        assert "risks" in sections

    def test_full_memo_has_10_sections(
        self, manager: TemplateManager
    ) -> None:
        """The full IC memo template should have exactly 10 sections."""
        template = manager.get_default_template("full_memo")
        sections = manager.get_sections_for_template(template)
        assert len(sections) == 10
        expected = [
            "company_overview", "problem_solution", "market", "product",
            "traction", "competition", "risks", "team", "financials",
            "recommendation",
        ]
        assert sections == expected
