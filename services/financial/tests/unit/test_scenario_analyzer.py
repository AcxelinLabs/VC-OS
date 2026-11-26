import pytest

from app.core.scenario_analyzer import ScenarioAnalyzer


@pytest.fixture
def analyzer():
    return ScenarioAnalyzer()


class TestScenarioAnalyzer:
    def test_base_scenario_runway(self, analyzer):
        scenarios = analyzer.analyze_runway(1_800_000, 180_000)
        base = [s for s in scenarios if s.name == "base"][0]
        assert base.runway_months == 10.0

    def test_optimistic_longer_than_base(self, analyzer):
        scenarios = analyzer.analyze_runway(1_800_000, 180_000)
        base = [s for s in scenarios if s.name == "base"][0]
        opt = [s for s in scenarios if s.name == "optimistic"][0]
        assert opt.runway_months >= base.runway_months

    def test_pessimistic_shorter_than_base(self, analyzer):
        scenarios = analyzer.analyze_runway(1_800_000, 180_000)
        base = [s for s in scenarios if s.name == "base"][0]
        pes = [s for s in scenarios if s.name == "pessimistic"][0]
        assert pes.runway_months <= base.runway_months

    def test_returns_three_scenarios(self, analyzer):
        scenarios = analyzer.analyze_runway(1_800_000, 180_000)
        assert len(scenarios) == 3

    def test_scenario_names_correct(self, analyzer):
        scenarios = analyzer.analyze_runway(1_800_000, 180_000)
        names = {s.name for s in scenarios}
        assert names == {"base", "optimistic", "pessimistic"}

    def test_zero_cash_returns_empty(self, analyzer):
        scenarios = analyzer.analyze_runway(0, 180_000)
        assert len(scenarios) == 0

    def test_zero_burn_returns_empty(self, analyzer):
        scenarios = analyzer.analyze_runway(1_800_000, 0)
        assert len(scenarios) == 0

    def test_optimistic_with_revenue_growth(self, analyzer):
        # With ARR, optimistic should last much longer
        scenarios = analyzer.analyze_runway(1_800_000, 180_000, current_arr=1_200_000)
        opt = [s for s in scenarios if s.name == "optimistic"][0]
        base_no_arr = analyzer.analyze_runway(1_800_000, 180_000)
        base = [s for s in base_no_arr if s.name == "base"][0]
        assert opt.runway_months > base.runway_months
