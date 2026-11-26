"""Tests for HealthScorer."""

from app.core.health_scorer import HealthScorer, _WEIGHTS


class TestHealthScorer:

    def setup_method(self):
        self.scorer = HealthScorer()

    # ------------------------------------------------------------------ #
    # compute_health_score
    # ------------------------------------------------------------------ #

    def test_compute_health_score_all_metrics(self):
        """When all KPI dimensions are populated the scorer returns a score and dimension dict."""
        kpis = {
            "runway_months": 18,
            "burn_rate": 50_000,
            "arr": 1_200_000,
            "gross_margin": 80,
            "new_customers": 25,
            "net_revenue_retention": 120,
            "ltv_cac": 4,
            "competitive_rank": 2,
            "headcount": 50,
            "exec_retention": 95,
        }
        previous_kpis = {
            "arr": 800_000,
            "mrr": 66_000,
            "headcount": 45,
        }
        kpis["mrr"] = 100_000  # current MRR

        overall, dimensions = self.scorer.compute_health_score(kpis, previous_kpis)

        assert 0 <= overall <= 100
        assert set(dimensions.keys()) == {
            "financial_health",
            "growth_trajectory",
            "team_stability",
            "market_position",
        }
        for dim_score in dimensions.values():
            assert 0 <= dim_score <= 100

    def test_compute_health_score_missing_data_uses_defaults(self):
        """With empty KPIs each dimension should fall back to a default score."""
        overall, dimensions = self.scorer.compute_health_score({})

        # financial_health default = 50, growth_trajectory = 50, team_stability = 80, market_position = 50
        assert dimensions["financial_health"] == 50.0
        assert dimensions["growth_trajectory"] == 50.0
        assert dimensions["team_stability"] == 80.0
        assert dimensions["market_position"] == 50.0

        expected_overall = round(
            50.0 * _WEIGHTS["financial_health"]
            + 50.0 * _WEIGHTS["growth_trajectory"]
            + 80.0 * _WEIGHTS["team_stability"]
            + 50.0 * _WEIGHTS["market_position"],
            2,
        )
        assert overall == expected_overall

    # ------------------------------------------------------------------ #
    # Dimension: financial_health
    # ------------------------------------------------------------------ #

    def test_financial_health_dimension(self):
        """Healthy financials should produce a high financial_health score."""
        kpis = {
            "runway_months": 24,
            "burn_rate": 30_000,
            "arr": 1_000_000,
            "gross_margin": 85,
        }
        score = HealthScorer._score_financial_health(kpis)

        # runway >= 18 -> 100, burn_ratio = 360k/1M = 0.36 -> 100, gross >= 80 -> 100
        assert score == 100.0

    # ------------------------------------------------------------------ #
    # Dimension: growth_trajectory
    # ------------------------------------------------------------------ #

    def test_growth_trajectory_dimension(self):
        """Strong ARR and MRR growth should yield a high growth score."""
        kpis = {"arr": 2_000_000, "mrr": 170_000, "new_customers": 30}
        previous = {"arr": 1_000_000, "mrr": 140_000}

        score = HealthScorer._score_growth_trajectory(kpis, previous)

        # arr growth = 100% -> 100, mrr growth ~21% -> 100, new_customers 30 -> 80
        assert score >= 80.0

    # ------------------------------------------------------------------ #
    # Weighted average
    # ------------------------------------------------------------------ #

    def test_weighted_average_correct(self):
        """The overall score must equal the weighted sum of dimensions (clamped)."""
        kpis = {
            "runway_months": 12,
            "burn_rate": 80_000,
            "arr": 500_000,
            "gross_margin": 60,
            "new_customers": 10,
            "net_revenue_retention": 105,
            "ltv_cac": 2,
            "headcount": 30,
            "exec_retention": 90,
        }
        previous = {"arr": 400_000, "mrr": 35_000, "headcount": 28}
        kpis["mrr"] = 42_000

        overall, dimensions = self.scorer.compute_health_score(kpis, previous)

        expected = sum(
            dimensions[dim] * weight for dim, weight in _WEIGHTS.items()
        )
        expected = round(max(0.0, min(100.0, expected)), 2)
        assert overall == expected

    # ------------------------------------------------------------------ #
    # Clamping
    # ------------------------------------------------------------------ #

    def test_score_clamped_0_to_100(self):
        """Even with extreme values the overall score stays within [0, 100]."""
        # Very poor metrics
        poor_kpis = {
            "runway_months": 1,
            "burn_rate": 500_000,
            "arr": 10_000,
            "gross_margin": 5,
            "new_customers": 0,
            "net_revenue_retention": 50,
            "ltv_cac": 0.2,
            "competitive_rank": 20,
            "exec_retention": 10,
        }
        previous = {"arr": 100_000, "mrr": 10_000, "headcount": 100}
        poor_kpis["mrr"] = 800
        poor_kpis["headcount"] = 40

        overall, _ = self.scorer.compute_health_score(poor_kpis, previous)
        assert 0 <= overall <= 100

        # Very strong metrics
        great_kpis = {
            "runway_months": 36,
            "burn_rate": 10_000,
            "arr": 5_000_000,
            "gross_margin": 95,
            "new_customers": 100,
            "net_revenue_retention": 150,
            "ltv_cac": 10,
            "competitive_rank": 1,
            "exec_retention": 100,
        }
        prev_great = {"arr": 2_500_000, "mrr": 200_000, "headcount": 50}
        great_kpis["mrr"] = 420_000
        great_kpis["headcount"] = 55

        overall2, _ = self.scorer.compute_health_score(great_kpis, prev_great)
        assert 0 <= overall2 <= 100
