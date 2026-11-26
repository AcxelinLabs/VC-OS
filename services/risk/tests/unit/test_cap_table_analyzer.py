import pytest

from app.core.cap_table_analyzer import CapTableAnalyzer


@pytest.fixture
def analyzer():
    return CapTableAnalyzer()


class TestCapTableAnalyzer:
    def test_small_option_pool_flagged(self, analyzer):
        issues = analyzer.analyze(
            {"option_pool_pct": 0.05, "founder_ownership_pct": 0.60, "has_vesting_schedules": True, "has_phantom_equity": False},
        )
        pool_issues = [i for i in issues if i["issue_type"] == "option_pool_too_small"]
        assert len(pool_issues) == 1
        assert pool_issues[0]["severity"] == "high"

    def test_founder_dilution_critical(self, analyzer):
        issues = analyzer.analyze(
            {"option_pool_pct": 0.15, "founder_ownership_pct": 0.15, "has_vesting_schedules": True, "has_phantom_equity": False},
        )
        dilution = [i for i in issues if i["issue_type"] == "founder_dilution"]
        assert len(dilution) == 1
        assert dilution[0]["severity"] == "critical"

    def test_founder_dilution_high(self, analyzer):
        issues = analyzer.analyze(
            {"option_pool_pct": 0.15, "founder_ownership_pct": 0.35, "has_vesting_schedules": True, "has_phantom_equity": False},
        )
        dilution = [i for i in issues if i["issue_type"] == "founder_dilution"]
        assert len(dilution) == 1
        assert dilution[0]["severity"] == "high"

    def test_clean_cap_table_no_issues(self, analyzer):
        issues = analyzer.analyze(
            {"option_pool_pct": 0.15, "founder_ownership_pct": 0.55, "has_vesting_schedules": True, "has_phantom_equity": False},
        )
        assert len(issues) == 0

    def test_phantom_equity_flagged(self, analyzer):
        issues = analyzer.analyze(
            {"option_pool_pct": 0.15, "founder_ownership_pct": 0.55, "has_vesting_schedules": True, "has_phantom_equity": True},
        )
        phantom = [i for i in issues if i["issue_type"] == "phantom_equity"]
        assert len(phantom) == 1

    def test_missing_vesting_flagged(self, analyzer):
        issues = analyzer.analyze(
            {"option_pool_pct": 0.15, "founder_ownership_pct": 0.55, "has_vesting_schedules": False, "has_phantom_equity": False},
        )
        vesting = [i for i in issues if i["issue_type"] == "missing_vesting"]
        assert len(vesting) == 1

    def test_empty_data_returns_empty(self, analyzer):
        assert analyzer.analyze({}) == []
