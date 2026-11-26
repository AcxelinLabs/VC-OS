"""Unit tests for the RulesEngine."""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from app.core.rules_engine import RulesEngine, ThesisFilter


@pytest.fixture
def engine() -> RulesEngine:
    return RulesEngine()


def _make_startup(sector: str = "fintech", stage: str = "seed", geo: str = "US") -> MagicMock:
    """Create a mock Startup with the given attributes."""
    startup = MagicMock()
    startup.sector = sector
    startup.stage = stage
    startup.geo = geo
    return startup


class TestPassesThesis:
    """Tests for passes_thesis."""

    def test_passes_thesis_all_empty_filters(self, engine: RulesEngine) -> None:
        """When all filter lists are empty, any startup should pass."""
        filters = ThesisFilter(
            allowed_sectors=[],
            allowed_stages=[],
            allowed_geos=[],
        )
        startup = _make_startup(sector="biotech", stage="series_a", geo="EU")
        assert engine.passes_thesis(startup, filters) is True

    def test_sector_filter_blocks_wrong_sector(self, engine: RulesEngine) -> None:
        """A startup in an unlisted sector should be blocked."""
        filters = ThesisFilter(
            allowed_sectors=["fintech", "healthtech"],
            allowed_stages=[],
            allowed_geos=[],
        )
        startup = _make_startup(sector="biotech")
        assert engine.passes_thesis(startup, filters) is False

    def test_sector_filter_allows_matching_sector(self, engine: RulesEngine) -> None:
        """A startup in a listed sector should pass."""
        filters = ThesisFilter(
            allowed_sectors=["fintech", "healthtech"],
            allowed_stages=[],
            allowed_geos=[],
        )
        startup = _make_startup(sector="Fintech")  # case-insensitive
        assert engine.passes_thesis(startup, filters) is True

    def test_stage_filter_blocks_wrong_stage(self, engine: RulesEngine) -> None:
        """A startup at an unlisted stage should be blocked."""
        filters = ThesisFilter(
            allowed_sectors=[],
            allowed_stages=["seed", "series_a"],
            allowed_geos=[],
        )
        startup = _make_startup(stage="growth")
        assert engine.passes_thesis(startup, filters) is False

    def test_geo_filter_blocks_wrong_geo(self, engine: RulesEngine) -> None:
        """A startup in an unlisted geography should be blocked."""
        filters = ThesisFilter(
            allowed_sectors=[],
            allowed_stages=[],
            allowed_geos=["us", "eu"],
        )
        startup = _make_startup(geo="APAC")
        assert engine.passes_thesis(startup, filters) is False

    def test_multiple_filters_all_must_pass(self, engine: RulesEngine) -> None:
        """A startup must pass ALL non-empty filters to be accepted."""
        filters = ThesisFilter(
            allowed_sectors=["fintech"],
            allowed_stages=["seed"],
            allowed_geos=["us"],
        )
        # Matches sector and stage but not geo
        startup = _make_startup(sector="fintech", stage="seed", geo="EU")
        assert engine.passes_thesis(startup, filters) is False

        # Matches all three
        startup_pass = _make_startup(sector="fintech", stage="seed", geo="US")
        assert engine.passes_thesis(startup_pass, filters) is True


class TestDisqualificationReason:
    """Tests for get_disqualification_reason."""

    def test_disqualification_reason_returns_none_when_passes(
        self, engine: RulesEngine
    ) -> None:
        """If a startup passes all filters, reason should be None."""
        filters = ThesisFilter(
            allowed_sectors=["fintech"],
            allowed_stages=["seed"],
            allowed_geos=["us"],
        )
        startup = _make_startup(sector="fintech", stage="seed", geo="US")
        assert engine.get_disqualification_reason(startup, filters) is None

    def test_disqualification_reason_returns_string_on_fail(
        self, engine: RulesEngine
    ) -> None:
        """If a startup is disqualified, a reason string should be returned."""
        filters = ThesisFilter(
            allowed_sectors=["fintech"],
            allowed_stages=[],
            allowed_geos=[],
        )
        startup = _make_startup(sector="biotech")
        reason = engine.get_disqualification_reason(startup, filters)
        assert reason is not None
        assert "biotech" in reason.lower() or "Sector" in reason
