import pytest

from app.core.red_flag_reporter import RedFlagReporter, SEVERITY_ORDER


@pytest.fixture
def reporter():
    return RedFlagReporter()


class TestRedFlagReporter:
    def test_aggregates_all_flag_sources(self, reporter):
        flags = reporter.aggregate_flags(
            contract_flags=[
                {"clause_type": "ip_assignment", "present": False, "excerpt": None, "risk_level": "high"},
            ],
            compliance_gaps={
                "gdpr": {"status": "non_compliant", "gaps": ["No DPA"]},
                "soc2": {"status": "compliant", "gaps": []},
                "hipaa": {"status": "compliant", "gaps": []},
            },
            adverse_events=[
                {"entity_name": "John Doe", "event_type": "litigation", "description": "Lawsuit", "severity": "high", "source_url": ""},
            ],
            financial_anomalies=[
                {"anomaly_type": "burn_spike", "severity": "high", "description": "Burn increased 40%"},
            ],
        )
        assert len(flags) >= 3

    def test_severity_ordering_critical_first(self, reporter):
        flags = reporter.aggregate_flags(
            contract_flags=[{"clause_type": "ip_assignment", "present": False, "excerpt": None, "risk_level": "high"}],
            adverse_events=[{"entity_name": "CEO", "event_type": "fraud", "description": "Fraud", "severity": "critical", "source_url": ""}],
            financial_anomalies=[{"anomaly_type": "burn_spike", "severity": "medium", "description": "Burn"}],
        )
        severity_indices = [SEVERITY_ORDER.get(f["severity"], 3) for f in flags]
        assert severity_indices == sorted(severity_indices)

    def test_empty_inputs_returns_empty(self, reporter):
        assert reporter.aggregate_flags() == []

    def test_gdpr_non_compliant_is_high(self, reporter):
        flags = reporter.aggregate_flags(compliance_gaps={
            "gdpr": {"status": "non_compliant", "gaps": ["No DPA"]},
            "soc2": {"status": "compliant", "gaps": []},
            "hipaa": {"status": "compliant", "gaps": []},
        })
        assert len(flags) == 1
        assert flags[0]["severity"] == "high"
