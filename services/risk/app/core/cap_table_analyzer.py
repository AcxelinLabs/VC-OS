from shared.utils.logging import get_logger

logger = get_logger(__name__)


class CapTableAnalyzer:
    """Analyzes cap table data for structural issues and anomalies (rule-based; no model call —
    the unused model-router parameter was removed 2026-11-18, F02-NR-01)."""

    def analyze(self, cap_table_data: dict) -> list[dict]:
        """Analyze cap table for common issues.

        Args:
            cap_table_data: Dict with cap table information. Expected keys:
                - option_pool_pct: float (e.g., 0.10 for 10%)
                - founder_ownership_pct: float (e.g., 0.40 for 40%)
                - has_vesting_schedules: bool
                - has_phantom_equity: bool
                - total_shares: int (optional)
                - shareholders: list[dict] (optional)

        Returns:
            List of issue dicts with keys: issue_type, severity, description.
        """
        if not cap_table_data:
            return []

        issues: list[dict] = []

        issues.extend(self._check_option_pool(cap_table_data))
        issues.extend(self._check_founder_dilution(cap_table_data))
        issues.extend(self._check_phantom_equity(cap_table_data))
        issues.extend(self._check_vesting_schedules(cap_table_data))

        return issues

    def _check_option_pool(self, data: dict) -> list[dict]:
        """Check if option pool is too small."""
        option_pool_pct = data.get("option_pool_pct")
        if option_pool_pct is None:
            return [{
                "issue_type": "option_pool_unknown",
                "severity": "medium",
                "description": "Option pool percentage not available in cap table data. "
                "Unable to assess option pool adequacy.",
            }]

        if option_pool_pct < 0.10:
            return [{
                "issue_type": "option_pool_too_small",
                "severity": "high",
                "description": f"Option pool is {option_pool_pct * 100:.1f}%, below the "
                f"recommended minimum of 10%. This may limit ability to attract "
                f"and retain key talent.",
            }]

        return []

    def _check_founder_dilution(self, data: dict) -> list[dict]:
        """Check if founders are over-diluted."""
        founder_pct = data.get("founder_ownership_pct")
        if founder_pct is None:
            return []

        if founder_pct < 0.40:
            severity = "critical" if founder_pct < 0.20 else "high"
            return [{
                "issue_type": "founder_dilution",
                "severity": severity,
                "description": f"Founder ownership is {founder_pct * 100:.1f}%, indicating "
                f"over {'60%' if founder_pct < 0.40 else '80%'} dilution. "
                f"Low founder ownership may signal misaligned incentives.",
            }]

        return []

    def _check_phantom_equity(self, data: dict) -> list[dict]:
        """Check for phantom equity concerns."""
        if data.get("has_phantom_equity"):
            return [{
                "issue_type": "phantom_equity",
                "severity": "medium",
                "description": "Phantom equity detected in cap table. This may create "
                "unexpected cash obligations at liquidity events.",
            }]
        return []

    def _check_vesting_schedules(self, data: dict) -> list[dict]:
        """Check for missing vesting schedules."""
        if data.get("has_vesting_schedules") is False:
            return [{
                "issue_type": "missing_vesting",
                "severity": "high",
                "description": "No vesting schedules found for key equity holders. "
                "Missing vesting exposes the company to dead equity risk.",
            }]
        return []
