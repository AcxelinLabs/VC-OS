"""Rules engine — applies fund thesis filters to determine startup eligibility."""
from __future__ import annotations

from dataclasses import dataclass, field

from app.models.startup import Startup


@dataclass
class ThesisFilter:
    """
    Holds allowlist filters derived from a ScorecardTemplate's thesis_filters_json.

    An empty list means "allow all" for that dimension.
    """

    allowed_sectors: list[str] = field(default_factory=list)
    allowed_stages: list[str] = field(default_factory=list)
    allowed_geos: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict) -> "ThesisFilter":
        """Build a ThesisFilter from a thesis_filters_json dict."""
        return cls(
            allowed_sectors=[s.lower() for s in data.get("sectors", [])],
            allowed_stages=[s.lower() for s in data.get("stages", [])],
            allowed_geos=[s.lower() for s in data.get("geos", [])],
        )


class RulesEngine:
    """Evaluates whether a startup passes a fund's thesis filters."""

    def passes_thesis(self, startup: Startup, filters: ThesisFilter) -> bool:
        """
        Return True if the startup satisfies all non-empty thesis filters.

        Rules:
        - If allowed_sectors is non-empty, startup.sector must be in it (case-insensitive).
        - If allowed_stages is non-empty, startup.stage must be in it (case-insensitive).
        - If allowed_geos is non-empty, startup.geo must be in it (case-insensitive).
        - All checks must pass.
        """
        # Sector check
        if filters.allowed_sectors:
            if (startup.sector or "").lower() not in filters.allowed_sectors:
                return False

        # Stage check
        if filters.allowed_stages:
            if (startup.stage or "").lower() not in filters.allowed_stages:
                return False

        # Geo check
        if filters.allowed_geos:
            if (startup.geo or "").lower() not in filters.allowed_geos:
                return False

        return True

    def get_disqualification_reason(
        self, startup: Startup, filters: ThesisFilter
    ) -> str | None:
        """
        Return a human-readable reason if the startup is disqualified, or
        None if it passes all filters.
        """
        if filters.allowed_sectors:
            sector = (startup.sector or "").lower()
            if sector not in filters.allowed_sectors:
                return (
                    f"Sector '{startup.sector}' is not in the fund's focus sectors: "
                    f"{filters.allowed_sectors}"
                )

        if filters.allowed_stages:
            stage = (startup.stage or "").lower()
            if stage not in filters.allowed_stages:
                return (
                    f"Stage '{startup.stage}' is not in the fund's target stages: "
                    f"{filters.allowed_stages}"
                )

        if filters.allowed_geos:
            geo = (startup.geo or "").lower()
            if geo not in filters.allowed_geos:
                return (
                    f"Geography '{startup.geo}' is not in the fund's target geographies: "
                    f"{filters.allowed_geos}"
                )

        return None
