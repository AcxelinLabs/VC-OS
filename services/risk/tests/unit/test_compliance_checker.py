"""ComplianceChecker through the real AI guard (F02-T04/T05/T07)."""

import json

import pytest

from app.core.compliance_checker import FRAMEWORKS, ComplianceChecker
from shared.llm.guard import GuardBlocked, GuardOutputInvalid
from shared.testing_guard import make_guard


@pytest.fixture
def checker():
    return ComplianceChecker()


def _result(gdpr="compliant", soc2="compliant", hipaa="compliant", gaps=None):
    gaps = gaps or {}
    return json.dumps({fw: {"status": st, "gaps": gaps.get(fw, [])}
                       for fw, st in (("gdpr", gdpr), ("soc2", soc2), ("hipaa", hipaa))})


class TestComplianceChecker:
    def test_gdpr_gap_detected(self, checker):
        guard, _ = make_guard(_result(gdpr="non_compliant", hipaa="not_applicable",
                                      gaps={"gdpr": ["No DPA found", "Missing consent mechanism"]}))
        result = checker.check_compliance(["Privacy policy document text"], guard)
        assert result["gdpr"]["status"] == "non_compliant" and len(result["gdpr"]["gaps"]) == 2
        assert result["hipaa"]["status"] == "not_applicable"

    def test_soc2_partial_compliance(self, checker):
        guard, _ = make_guard(_result(soc2="partial", hipaa="non_compliant",
                                      gaps={"soc2": ["Missing incident response plan"], "hipaa": ["No BAA"]}))
        result = checker.check_compliance(["Security documentation"], guard)
        assert result["soc2"]["status"] == "partial" and len(result["soc2"]["gaps"]) == 1

    def test_all_clear_compliance(self, checker):
        guard, router = make_guard(_result())
        result = checker.check_compliance(["Doc A", "Doc B"], guard)
        assert all(result[fw]["status"] == "compliant" for fw in FRAMEWORKS)
        assert router.calls[0]["prompt"].count("<untrusted_document") == 2   # one item per document

    def test_handles_empty_documents_by_rule(self, checker):
        guard, router = make_guard()
        result = checker.check_compliance([], guard)
        assert all(result[fw]["status"] == "non_compliant" for fw in FRAMEWORKS) and router.calls == []

    def test_llm_failure_propagates_instead_of_a_fake_result(self, checker):
        guard, _ = make_guard(error=RuntimeError("LLM error"))
        with pytest.raises(RuntimeError):
            checker.check_compliance(["Some document"], guard)

    def test_incomplete_output_fails_closed(self, checker):
        bad = json.dumps({"gdpr": {"status": "compliant", "gaps": []}})   # soc2 / hipaa missing
        guard, _ = make_guard(bad, bad)
        with pytest.raises(GuardOutputInvalid):
            checker.check_compliance(["Some document"], guard)

    def test_document_with_phi_is_blocked_before_the_model(self, checker):
        guard, router = make_guard(_result())
        with pytest.raises(GuardBlocked):
            checker.check_compliance(["Patient ID: P-55102, diagnosis attached"], guard)
        assert router.calls == []


# ---- LIVE (real model per routing, R-EV-08) ----------------------------------------------

def test_live_compliance_signals():
    from shared.testing_live import require_paid_api
    require_paid_api("anthropic")   # paid API: paused until deployment when VCOS_PAID_API_PAUSED=1
    from shared.testing_live import live_guard, require_live

    require_live("ANTHROPIC_API_KEY")   # ANALYSIS tier, chosen by measured quality
    docs = ["Security overview: Acme Robotics sells warehouse-robot software to US logistics companies. "
            "We do not collect or process any health information. Customer data is encrypted at rest "
            "(AES-256) and in transit (TLS 1.2+). Access is role-based with SSO and MFA. We have no SOC 2 "
            "report yet; an audit is planned for next year. We have no customers or users in the EU."]
    result = ComplianceChecker().check_compliance(docs, live_guard(purpose="risk"))
    assert set(result) == set(FRAMEWORKS)
    assert result["hipaa"]["status"] == "not_applicable"
    assert result["soc2"]["status"] in {"partial", "non_compliant"}
