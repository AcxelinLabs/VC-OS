"""Tests for AlertEngine."""

from app.core.alert_engine import AlertEngine, _DEFAULT_THRESHOLDS


class TestAlertEngine:

    def setup_method(self):
        self.engine = AlertEngine()

    # ------------------------------------------------------------------ #
    # Individual alert triggers
    # ------------------------------------------------------------------ #

    def test_runway_critical_alert_triggered(self):
        """Runway below the default threshold (6 months) should produce an alert."""
        kpis = {"runway_months": 4}
        alerts = self.engine.evaluate_alerts(kpis)

        assert len(alerts) == 1
        alert = alerts[0]
        assert alert["alert_type"] == "runway_critical"
        assert alert["severity"] == "high"
        assert alert["metric_name"] == "runway_months"
        assert alert["actual_value"] == 4
        assert alert["threshold_value"] == _DEFAULT_THRESHOLDS["runway_months"]

        # Very critical runway (< 3)
        kpis_critical = {"runway_months": 2}
        alerts_critical = self.engine.evaluate_alerts(kpis_critical)
        assert alerts_critical[0]["severity"] == "critical"

    def test_burn_multiple_exceeded_alert(self):
        """Burn multiple above 5x should trigger a burn_exceeded alert."""
        kpis = {"burn_multiple": 7}
        alerts = self.engine.evaluate_alerts(kpis)

        assert len(alerts) == 1
        assert alerts[0]["alert_type"] == "burn_exceeded"
        assert alerts[0]["severity"] == "high"
        assert alerts[0]["actual_value"] == 7

        # Very high burn -> critical
        kpis_extreme = {"burn_multiple": 12}
        alerts_extreme = self.engine.evaluate_alerts(kpis_extreme)
        assert alerts_extreme[0]["severity"] == "critical"

    def test_churn_rate_alert(self):
        """Churn rate above 10% triggers a negative_signal alert."""
        kpis = {"churn_rate_pct": 15}
        alerts = self.engine.evaluate_alerts(kpis)

        assert len(alerts) == 1
        assert alerts[0]["alert_type"] == "negative_signal"
        assert alerts[0]["severity"] == "medium"
        assert alerts[0]["actual_value"] == 15

        # High churn > 20 -> severity high
        kpis_high = {"churn_rate_pct": 25}
        alerts_high = self.engine.evaluate_alerts(kpis_high)
        assert alerts_high[0]["severity"] == "high"

    def test_arr_decline_alert(self):
        """ARR declining more than 15% from previous period triggers alert."""
        kpis = {"arr": 800_000}
        previous = {"arr": 1_000_000}  # 20% decline

        alerts = self.engine.evaluate_alerts(kpis, previous)

        assert len(alerts) == 1
        assert alerts[0]["alert_type"] == "missed_target"
        assert alerts[0]["severity"] == "high"
        assert alerts[0]["metric_name"] == "arr"

    # ------------------------------------------------------------------ #
    # No alerts on healthy metrics
    # ------------------------------------------------------------------ #

    def test_no_alerts_on_healthy_metrics(self):
        """Healthy KPIs should produce zero alerts."""
        kpis = {
            "runway_months": 18,
            "burn_multiple": 2,
            "churn_rate_pct": 3,
            "arr": 2_000_000,
        }
        previous = {"arr": 1_800_000}  # ~11% growth, well within threshold

        alerts = self.engine.evaluate_alerts(kpis, previous)
        assert alerts == []

    # ------------------------------------------------------------------ #
    # Custom thresholds
    # ------------------------------------------------------------------ #

    def test_custom_thresholds_applied(self):
        """Providing custom thresholds should override the defaults."""
        kpis = {"runway_months": 8}

        # Default threshold is 6 so 8 months should NOT trigger
        assert self.engine.evaluate_alerts(kpis) == []

        # Custom threshold raises the bar to 9 months
        custom = {"runway_months": 9}
        alerts = self.engine.evaluate_alerts(kpis, thresholds=custom)
        assert len(alerts) == 1
        assert alerts[0]["alert_type"] == "runway_critical"
        assert alerts[0]["threshold_value"] == 9

    # ------------------------------------------------------------------ #
    # Executive departure detection
    # ------------------------------------------------------------------ #

    def test_exec_departure_detection(self):
        """New departure language should trigger an exec_departure alert."""
        current = "The CTO has resigned effective next month."
        previous = "The CTO led a successful product launch."

        result = AlertEngine.detect_exec_departure(current, previous)

        assert result is not None
        assert result["alert_type"] == "exec_departure"
        assert result["severity"] == "high"
        assert "resigned" in result["description"]

        # When keyword already existed in previous text, no alert
        previous_with_keyword = "Previously someone resigned last year."
        result_none = AlertEngine.detect_exec_departure(current, previous_with_keyword)
        assert result_none is None

        # No departure keywords at all
        result_clean = AlertEngine.detect_exec_departure(
            "The company is growing fast.", "Everything is stable."
        )
        assert result_clean is None
