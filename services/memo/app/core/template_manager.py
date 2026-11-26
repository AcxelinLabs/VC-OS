"""Manage memo templates and their section configurations."""
from __future__ import annotations

IC_MEMO_TEMPLATE: dict = {
    "name": "IC Memo",
    "template_type": "full_memo",
    "sections": [
        "company_overview",
        "problem_solution",
        "market",
        "product",
        "traction",
        "competition",
        "risks",
        "team",
        "financials",
        "recommendation",
    ],
}

PARTNER_NOTE_TEMPLATE: dict = {
    "name": "Partner Note",
    "template_type": "partner_note",
    "sections": [
        "company_overview",
        "traction",
        "risks",
        "recommendation",
    ],
}

IC_BRIEF_TEMPLATE: dict = {
    "name": "IC Brief",
    "template_type": "ic_brief",
    "sections": [
        "company_overview",
        "market",
        "financials",
        "recommendation",
    ],
}

_TEMPLATES: dict[str, dict] = {
    "full_memo": IC_MEMO_TEMPLATE,
    "partner_note": PARTNER_NOTE_TEMPLATE,
    "ic_brief": IC_BRIEF_TEMPLATE,
}


class TemplateManager:
    """Provides access to built-in and custom memo templates."""

    def get_default_template(self, template_type: str = "full_memo") -> dict:
        """Return the built-in template for the given type.

        Falls back to full_memo if the type is not recognized.
        """
        return _TEMPLATES.get(template_type, IC_MEMO_TEMPLATE)

    def get_sections_for_template(self, template: dict) -> list[str]:
        """Return the ordered list of section names from a template."""
        return list(template.get("sections", []))

    def list_templates(self) -> list[dict]:
        """Return all built-in templates."""
        return list(_TEMPLATES.values())
