import pytest

from app.core.anomaly_detector import AnomalyDetector


@pytest.fixture
def detector():
    return AnomalyDetector()


class TestAnomalyDetector:
    def test_runway_critical_below_6_months(self, detector):
        kpis = {"runway_months": 4.0}
        anomalies = detector.detect(kpis)
        assert len(anomalies) == 1
        assert anomalies[0].anomaly_type == "runway_critical"
        assert anomalies[0].severity == "critical"

    def test_runway_ok_above_6_months(self, detector):
        kpis = {"runway_months": 12.0}
        anomalies = detector.detect(kpis)
        assert len(anomalies) == 0

    def test_burn_spike_25pct_increase(self, detector):
        current = {"burn_rate": 250_000}
        previous = {"burn_rate": 180_000}
        anomalies = detector.detect(current, previous)
        burn_spikes = [a for a in anomalies if a.anomaly_type == "burn_spike"]
        assert len(burn_spikes) == 1
        assert burn_spikes[0].severity == "high"

    def test_burn_spike_not_triggered_below_threshold(self, detector):
        current = {"burn_rate": 200_000}
        previous = {"burn_rate": 180_000}
        anomalies = detector.detect(current, previous)
        burn_spikes = [a for a in anomalies if a.anomaly_type == "burn_spike"]
        assert len(burn_spikes) == 0

    def test_revenue_cliff_15pct_drop(self, detector):
        current = {"arr": 1_700_000}
        previous = {"arr": 2_400_000}
        anomalies = detector.detect(current, previous)
        cliffs = [a for a in anomalies if a.anomaly_type == "revenue_cliff"]
        assert len(cliffs) == 1
        assert cliffs[0].severity == "high"

    def test_cac_jump_30pct_increase(self, detector):
        current = {"cac": 13_000}
        previous = {"cac": 8_500}
        anomalies = detector.detect(current, previous)
        jumps = [a for a in anomalies if a.anomaly_type == "cac_jump"]
        assert len(jumps) == 1
        assert jumps[0].severity == "medium"

    def test_churn_spike_5pp_increase(self, detector):
        current = {"churn_rate_pct": 12.0}
        previous = {"churn_rate_pct": 5.0}
        anomalies = detector.detect(current, previous)
        spikes = [a for a in anomalies if a.anomaly_type == "churn_spike"]
        assert len(spikes) == 1

    def test_no_anomalies_on_healthy_metrics(self, detector):
        current = {"runway_months": 18.0, "burn_rate": 180_000, "arr": 2_400_000, "cac": 8_500, "churn_rate_pct": 3.0}
        previous = {"burn_rate": 175_000, "arr": 2_200_000, "cac": 8_200, "churn_rate_pct": 2.8}
        anomalies = detector.detect(current, previous)
        assert len(anomalies) == 0

    def test_no_anomalies_when_no_previous(self, detector):
        current = {"burn_rate": 250_000, "arr": 1_000_000}
        anomalies = detector.detect(current, None)
        # Only runway-based anomalies possible without previous, and runway not set
        assert len(anomalies) == 0
