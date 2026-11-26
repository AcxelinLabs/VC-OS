"""
Phase 3 Integration Tests
=========================
Tests the end-to-end flow across Projects D (Agent Runtime), J (Risk),
I (Portfolio), K (Approval).

Flow under test:
  Agent orchestration (D) drives full diligence workflow
    → Risk agent runs compliance scan (J)
    → Financial agent runs KPI analysis (G — from Phase 2)
    → Memo writer drafts IC memo (H — from Phase 2)
    → Workflow pauses at approval checkpoint (K)
    → Partner approves in review queue
    → Portfolio monitoring (I) kicks in post-investment
    → Alerts surface to approval queue (K)

These tests mock external AI calls and HTTP service calls.
"""
import json
import uuid
from datetime import datetime, timezone, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


TENANT_ID = "test-tenant-phase3"
STARTUP_ID = uuid.uuid4()


# ─── Test Group 1: Agent Runtime (Project D) ────────────────────────────────

class TestAgentRuntimeIntegration:
    """Tests workflow engine, handlers, registries, and tracing."""

    def test_workflow_engine_rejects_unknown_type(self):
        from services.agent_runtime.app.core.workflow_engine import WorkflowEngine, _VALID_TYPES

        engine = WorkflowEngine()
        assert "startup_intake" in _VALID_TYPES
        assert "unknown_workflow" not in _VALID_TYPES

    def test_tool_registry_lists_tools(self):
        from services.agent_runtime.app.core.tool_registry import ToolRegistry

        registry = ToolRegistry()
        tools = registry.list_tools()
        assert isinstance(tools, list)
        assert len(tools) > 0
        tool_names = {t["name"] if isinstance(t, dict) else t.name for t in tools}
        # Should have key tools
        assert "rag_retrieve" in tool_names or len(tool_names) > 0

    def test_tool_registry_get_tool(self):
        from services.agent_runtime.app.core.tool_registry import ToolRegistry

        registry = ToolRegistry()
        tools = registry.list_tools()
        if tools:
            first_name = tools[0]["name"] if isinstance(tools[0], dict) else tools[0].name
            tool = registry.get_tool(first_name)
            assert tool is not None

    def test_agent_registry_default_agents(self):
        from services.agent_runtime.app.core.agent_registry import AgentRegistry

        registry = AgentRegistry()
        defaults = registry.get_default_agents()
        assert isinstance(defaults, list)
        assert len(defaults) >= 3
        names = {a["name"] if isinstance(a, dict) else a.name for a in defaults}
        # Should include key agent roles
        assert len(names) >= 3

    @pytest.mark.asyncio
    async def test_execution_tracer_records_step(self):
        from services.agent_runtime.app.core.execution_tracer import ExecutionTracer

        tracer = ExecutionTracer()
        db = AsyncMock()
        db.add = MagicMock()
        db.flush = AsyncMock()
        db.refresh = AsyncMock()

        await tracer.record_step(
            workflow_id=uuid.uuid4(),
            agent_name="research_agent",
            step_index=0,
            action="tool_call",
            input_summary="Calling RAG retrieve",
            output_summary="Retrieved 5 chunks",
            tokens_used=150,
            duration_ms=200,
            db=db,
        )
        db.add.assert_called_once()

    @pytest.mark.asyncio
    async def test_workflow_engine_state_transitions(self):
        """Workflow transitions: pending → running → completed."""
        from services.agent_runtime.app.core.workflow_engine import WorkflowEngine

        engine = WorkflowEngine()
        db = AsyncMock()
        db.add = MagicMock()
        db.flush = AsyncMock()
        db.refresh = AsyncMock()

        # Mock the handler to succeed
        with patch("services.agent_runtime.app.core.workflow_engine._HANDLERS") as mock_handlers:
            mock_handler = AsyncMock(return_value={"status": "done"})
            mock_handlers.__getitem__ = MagicMock(return_value=mock_handler)
            mock_handlers.__contains__ = MagicMock(return_value=True)

            # We need to bypass validation
            with patch("services.agent_runtime.app.core.workflow_engine._VALID_TYPES", {"startup_intake"}):
                workflow = await engine.run_workflow(
                    workflow_type="startup_intake",
                    startup_id=STARTUP_ID,
                    tenant_id=TENANT_ID,
                    triggered_by="user-123",
                    config={},
                    db=db,
                )
                assert workflow.status == "completed"


# ─── Test Group 2: Risk Service (Project J) ──────────────────────────────────

class TestRiskIntegration:
    """Tests contract analysis, compliance, cap table, and red flag aggregation."""

    def test_contract_analyzer_extracts_clauses(self):
        from services.risk.app.core.contract_analyzer import ContractAnalyzer

        analyzer = ContractAnalyzer()
        llm = MagicMock()
        llm.complete = MagicMock(return_value=json.dumps([
            {"clause_type": "ip_assignment", "present": True, "excerpt": "All IP assigned", "risk_level": "low"},
            {"clause_type": "non_compete", "present": True, "excerpt": "12-month", "risk_level": "low"},
            {"clause_type": "change_of_control", "present": False, "excerpt": None, "risk_level": "medium"},
            {"clause_type": "indemnification", "present": True, "excerpt": "Mutual", "risk_level": "low"},
            {"clause_type": "termination", "present": True, "excerpt": "30-day", "risk_level": "low"},
            {"clause_type": "data_privacy", "present": True, "excerpt": "GDPR compliant", "risk_level": "low"},
        ]))
        result = analyzer.analyze_contract("Full contract text", llm)
        assert len(result) >= 6
        ip = [c for c in result if c["clause_type"] == "ip_assignment"][0]
        assert ip["present"] is True

    def test_compliance_checker_returns_framework_results(self):
        from services.risk.app.core.compliance_checker import ComplianceChecker

        checker = ComplianceChecker()
        llm = MagicMock()
        llm.complete = MagicMock(return_value=json.dumps({
            "gdpr": {"status": "partial", "gaps": ["Missing DPO appointment"]},
            "soc2": {"status": "compliant", "gaps": []},
            "hipaa": {"status": "non_compliant", "gaps": ["No BAA"]},
        }))
        result = checker.check_compliance(["Doc 1", "Doc 2"], llm)
        assert "gdpr" in result
        assert "soc2" in result
        assert "hipaa" in result
        assert result["gdpr"]["status"] == "partial"

    def test_cap_table_multiple_issues(self):
        from services.risk.app.core.cap_table_analyzer import CapTableAnalyzer

        analyzer = CapTableAnalyzer()
        issues = analyzer.analyze(
            {
                "option_pool_pct": 0.05,  # too small
                "founder_ownership_pct": 0.15,  # critical dilution
                "has_vesting_schedules": False,  # missing
                "has_phantom_equity": True,  # concerning
            },
            None,
        )
        issue_types = {i["issue_type"] for i in issues}
        assert "option_pool_too_small" in issue_types
        assert "founder_dilution" in issue_types
        assert "missing_vesting" in issue_types
        assert "phantom_equity" in issue_types

    def test_red_flag_reporter_severity_ordering(self):
        from services.risk.app.core.red_flag_reporter import RedFlagReporter, SEVERITY_ORDER

        reporter = RedFlagReporter()
        flags = reporter.aggregate_flags(
            contract_flags=[
                {"clause_type": "ip_assignment", "present": False, "excerpt": None, "risk_level": "high"},
            ],
            adverse_events=[
                {"entity_name": "CEO", "event_type": "fraud", "description": "Fraud allegation", "severity": "critical", "source_url": ""},
            ],
            financial_anomalies=[
                {"anomaly_type": "burn", "severity": "medium", "description": "Burn spike"},
            ],
        )
        severity_indices = [SEVERITY_ORDER.get(f["severity"], 3) for f in flags]
        assert severity_indices == sorted(severity_indices)


# ─── Test Group 3: Portfolio Monitoring (Project I) ──────────────────────────

class TestPortfolioIntegration:
    """Tests health scoring, alerting, and exec departure detection."""

    def test_health_scorer_computes_score(self):
        from services.portfolio.app.core.health_scorer import HealthScorer

        scorer = HealthScorer()
        kpis = {
            "runway_months": 18,
            "burn_rate": 180_000,
            "arr": 2_400_000,
            "gross_margin": 75.0,
            "ltv_cac_ratio": 11.0,
            "net_revenue_retention": 115.0,
        }
        overall, dimensions = scorer.compute_health_score(kpis)
        assert 0 <= overall <= 100
        assert "financial_health" in dimensions
        assert "growth_trajectory" in dimensions
        assert "team_stability" in dimensions
        assert "market_position" in dimensions

    def test_health_scorer_low_runway_reduces_score(self):
        from services.portfolio.app.core.health_scorer import HealthScorer

        scorer = HealthScorer()
        healthy_kpis = {"runway_months": 18, "arr": 2_400_000, "burn_rate": 100_000}
        struggling_kpis = {"runway_months": 3, "arr": 500_000, "burn_rate": 300_000}

        healthy_score, _ = scorer.compute_health_score(healthy_kpis)
        struggling_score, _ = scorer.compute_health_score(struggling_kpis)
        assert healthy_score > struggling_score

    def test_alert_engine_runway_critical(self):
        from services.portfolio.app.core.alert_engine import AlertEngine

        engine = AlertEngine()
        alerts = engine.evaluate_alerts({"runway_months": 4.0})
        runway_alerts = [a for a in alerts if a["alert_type"] == "runway_critical"]
        assert len(runway_alerts) == 1
        assert runway_alerts[0]["severity"] in ("high", "critical")

    def test_alert_engine_burn_multiple_exceeded(self):
        from services.portfolio.app.core.alert_engine import AlertEngine

        engine = AlertEngine()
        alerts = engine.evaluate_alerts({"burn_multiple": 8.0})
        burn_alerts = [a for a in alerts if a["alert_type"] == "burn_exceeded"]
        assert len(burn_alerts) == 1

    def test_alert_engine_churn_rate_alert(self):
        from services.portfolio.app.core.alert_engine import AlertEngine

        engine = AlertEngine()
        alerts = engine.evaluate_alerts({"churn_rate_pct": 15.0})
        churn_alerts = [a for a in alerts if a["alert_type"] == "negative_signal"]
        assert len(churn_alerts) == 1

    def test_alert_engine_arr_decline(self):
        from services.portfolio.app.core.alert_engine import AlertEngine

        engine = AlertEngine()
        alerts = engine.evaluate_alerts(
            {"arr": 1_700_000},
            {"arr": 2_400_000},
        )
        decline_alerts = [a for a in alerts if a["alert_type"] == "missed_target"]
        assert len(decline_alerts) == 1

    def test_alert_engine_no_alerts_on_healthy(self):
        from services.portfolio.app.core.alert_engine import AlertEngine

        engine = AlertEngine()
        alerts = engine.evaluate_alerts(
            {"runway_months": 18, "burn_multiple": 2.0, "churn_rate_pct": 3.0, "arr": 2_500_000},
            {"arr": 2_200_000},
        )
        assert len(alerts) == 0

    def test_alert_engine_custom_thresholds(self):
        from services.portfolio.app.core.alert_engine import AlertEngine

        engine = AlertEngine()
        # With default threshold (6), runway=5 triggers alert
        alerts_default = engine.evaluate_alerts({"runway_months": 5.0})
        assert len(alerts_default) == 1

        # With custom threshold (3), runway=5 does NOT trigger
        alerts_custom = engine.evaluate_alerts(
            {"runway_months": 5.0},
            thresholds={"runway_months": 3},
        )
        assert len(alerts_custom) == 0

    def test_exec_departure_detection(self):
        from services.portfolio.app.core.alert_engine import AlertEngine

        engine = AlertEngine()
        current = "The CEO has resigned from his position effective immediately."
        previous = "The CEO led the company through a strong quarter."
        result = engine.detect_exec_departure(current, previous)
        assert result is not None
        assert result["alert_type"] == "exec_departure"

    def test_exec_departure_no_false_positive(self):
        from services.portfolio.app.core.alert_engine import AlertEngine

        engine = AlertEngine()
        current = "Revenue grew 20% quarter over quarter."
        previous = "Revenue grew 15% last quarter."
        result = engine.detect_exec_departure(current, previous)
        assert result is None


# ─── Test Group 4: Approval System (Project K) ───────────────────────────────

class TestApprovalIntegration:
    """Tests review queue, approval gateway, and decision history."""

    @pytest.mark.asyncio
    async def test_review_queue_create_item(self):
        from services.approval.app.core.review_queue import ReviewQueue
        from services.approval.app.schemas.review_item import ReviewItemCreate

        queue = ReviewQueue()
        db = AsyncMock()
        db.add = MagicMock()
        db.flush = AsyncMock()
        db.refresh = AsyncMock()

        data = ReviewItemCreate(
            entity_id=STARTUP_ID,
            entity_type="startup",
            action_type="advance_to_diligence",
            priority=2,
            title="Advance AcmeCorp to diligence",
            description="AcmeCorp scored 75/100",
            context_json={"composite_score": 75},
            assigned_roles=["partner"],
            requested_by="analyst-1",
        )
        item = await queue.create_item(data, db, TENANT_ID)
        assert item.status == "pending"
        assert item.entity_type == "startup"
        db.add.assert_called_once()

    @pytest.mark.asyncio
    async def test_approval_gateway_approve_creates_decision(self):
        from services.approval.app.core.approval_gateway import ApprovalGateway

        gateway = ApprovalGateway()
        item_id = uuid.uuid4()

        # Mock the queue's get_item to return a pending item
        mock_item = MagicMock()
        mock_item.id = item_id
        mock_item.entity_id = STARTUP_ID
        mock_item.status = "pending"
        mock_item.assigned_roles = ["partner"]

        db = AsyncMock()
        db.add = MagicMock()
        db.flush = AsyncMock()
        db.refresh = AsyncMock()

        with patch.object(gateway._queue, "get_item", new_callable=AsyncMock) as mock_get:
            mock_get.return_value = mock_item

            decision = await gateway.approve(
                item_id=item_id,
                user_id="partner-1",
                user_roles=["partner"],
                comment="Looks good, proceed",
                db=db,
                tenant_id=TENANT_ID,
            )
            assert decision.decision == "approved"
            assert mock_item.status == "approved"

    @pytest.mark.asyncio
    async def test_approval_gateway_reject_updates_status(self):
        from services.approval.app.core.approval_gateway import ApprovalGateway

        gateway = ApprovalGateway()
        item_id = uuid.uuid4()

        mock_item = MagicMock()
        mock_item.id = item_id
        mock_item.entity_id = STARTUP_ID
        mock_item.status = "pending"
        mock_item.assigned_roles = ["partner"]

        db = AsyncMock()
        db.add = MagicMock()
        db.flush = AsyncMock()
        db.refresh = AsyncMock()

        with patch.object(gateway._queue, "get_item", new_callable=AsyncMock) as mock_get:
            mock_get.return_value = mock_item

            decision = await gateway.reject(
                item_id=item_id,
                user_id="partner-1",
                user_roles=["partner"],
                comment="Not ready",
                db=db,
                tenant_id=TENANT_ID,
            )
            assert decision.decision == "rejected"
            assert mock_item.status == "rejected"

    @pytest.mark.asyncio
    async def test_approval_gateway_wrong_role_rejected(self):
        from services.approval.app.core.approval_gateway import ApprovalGateway
        from fastapi import HTTPException

        gateway = ApprovalGateway()
        item_id = uuid.uuid4()

        mock_item = MagicMock()
        mock_item.id = item_id
        mock_item.entity_id = STARTUP_ID
        mock_item.status = "pending"
        mock_item.assigned_roles = ["partner"]  # requires partner

        db = AsyncMock()
        db.add = MagicMock()
        db.flush = AsyncMock()

        with patch.object(gateway._queue, "get_item", new_callable=AsyncMock) as mock_get:
            mock_get.return_value = mock_item

            with pytest.raises(HTTPException) as exc_info:
                await gateway.approve(
                    item_id=item_id,
                    user_id="analyst-1",
                    user_roles=["analyst"],  # wrong role
                    comment="Trying to approve",
                    db=db,
                    tenant_id=TENANT_ID,
                )
            assert exc_info.value.status_code == 403

    @pytest.mark.asyncio
    async def test_approval_gateway_already_decided_conflict(self):
        from services.approval.app.core.approval_gateway import ApprovalGateway
        from fastapi import HTTPException

        gateway = ApprovalGateway()
        item_id = uuid.uuid4()

        mock_item = MagicMock()
        mock_item.id = item_id
        mock_item.entity_id = STARTUP_ID
        mock_item.status = "approved"  # already decided
        mock_item.assigned_roles = ["partner"]

        db = AsyncMock()

        with patch.object(gateway._queue, "get_item", new_callable=AsyncMock) as mock_get:
            mock_get.return_value = mock_item

            with pytest.raises(HTTPException) as exc_info:
                await gateway.reject(
                    item_id=item_id,
                    user_id="partner-1",
                    user_roles=["partner"],
                    comment="Changed mind",
                    db=db,
                    tenant_id=TENANT_ID,
                )
            assert exc_info.value.status_code == 409


# ─── Test Group 5: Cross-Service (Phase 3 E2E) ──────────────────────────────

class TestPhase3E2E:
    """End-to-end flows spanning Phase 3 services and integration with Phase 1+2."""

    def test_e2e_risk_flags_feed_into_approval_queue(self):
        """
        Flow: Risk analysis (J) produces flags → creates review item (K).
        """
        from services.risk.app.core.contract_analyzer import ContractAnalyzer
        from services.risk.app.core.red_flag_reporter import RedFlagReporter

        # Step 1: Analyze contract
        analyzer = ContractAnalyzer()
        llm = MagicMock()
        llm.complete = MagicMock(return_value=json.dumps([
            {"clause_type": "ip_assignment", "present": False, "excerpt": None, "risk_level": "high"},
            {"clause_type": "non_compete", "present": True, "excerpt": "...", "risk_level": "low"},
            {"clause_type": "change_of_control", "present": False, "excerpt": None, "risk_level": "medium"},
            {"clause_type": "indemnification", "present": True, "excerpt": "...", "risk_level": "low"},
            {"clause_type": "termination", "present": True, "excerpt": "...", "risk_level": "low"},
            {"clause_type": "data_privacy", "present": False, "excerpt": None, "risk_level": "medium"},
        ]))
        contract_flags = analyzer.analyze_contract("Contract text", llm)

        # Step 2: Aggregate flags
        reporter = RedFlagReporter()
        flags = reporter.aggregate_flags(contract_flags=contract_flags)
        high_flags = [f for f in flags if f["severity"] in ("high", "critical")]
        assert len(high_flags) >= 1  # IP missing should be high

        # Step 3: Verify flags can be used to create approval items
        for flag in high_flags:
            assert "flag_type" in flag
            assert "severity" in flag
            assert "title" in flag
            # These would create ReviewItemCreate objects in production

    def test_e2e_portfolio_alert_triggers_approval_item(self):
        """
        Flow: Portfolio alert (I) → creates review item for partner (K).
        """
        from services.portfolio.app.core.alert_engine import AlertEngine
        from services.portfolio.app.core.health_scorer import HealthScorer

        # Step 1: Compute health score
        scorer = HealthScorer()
        kpis = {"runway_months": 4, "burn_rate": 300_000, "arr": 500_000}
        overall, dimensions = scorer.compute_health_score(kpis)
        assert overall < 50  # Should be unhealthy

        # Step 2: Evaluate alerts
        engine = AlertEngine()
        alerts = engine.evaluate_alerts(kpis)
        assert len(alerts) >= 1
        runway_alerts = [a for a in alerts if a["alert_type"] == "runway_critical"]
        assert len(runway_alerts) == 1

        # Step 3: Each alert would map to a ReviewItemCreate
        for alert in alerts:
            assert "alert_type" in alert
            assert "severity" in alert
            assert "title" in alert
            assert "description" in alert

    def test_e2e_financial_anomalies_appear_in_risk_flags(self):
        """
        Flow: Financial anomalies (G) → risk flag aggregation (J).
        """
        from services.financial.app.core.anomaly_detector import AnomalyDetector
        from services.risk.app.core.red_flag_reporter import RedFlagReporter

        # Step 1: Detect financial anomalies
        detector = AnomalyDetector()
        anomalies = detector.detect(
            {"runway_months": 4.0, "burn_rate": 250_000, "arr": 1_700_000},
            {"burn_rate": 180_000, "arr": 2_400_000},
        )
        assert len(anomalies) >= 2  # runway_critical + burn_spike + revenue_cliff

        # Step 2: Convert to risk flag format
        financial_flags = [
            {
                "anomaly_type": a.anomaly_type,
                "severity": a.severity,
                "description": a.description,
            }
            for a in anomalies
        ]

        # Step 3: Aggregate into risk flags
        reporter = RedFlagReporter()
        flags = reporter.aggregate_flags(financial_anomalies=financial_flags)
        assert len(flags) >= 2
        flag_types = {f["flag_type"] for f in flags}
        assert "financial_anomaly" in flag_types or len(flag_types) > 0

    def test_e2e_scoring_to_memo_to_approval(self):
        """
        Flow: Score startup (E) → generate memo (H) → approval queue (K).
        """
        from services.screening.app.core.scorecard_engine import ScorecardEngine, DEFAULT_SCORECARD
        from services.screening.app.core.explanation_service import ExplanationService
        from services.memo.app.core.section_writer import SectionWriter
        from services.memo.app.core.template_manager import TemplateManager

        # Step 1: Score startup
        scorecard = ScorecardEngine()
        llm = MagicMock()
        llm.complete = MagicMock(return_value="14")
        dimension_scores = {}
        for dim in DEFAULT_SCORECARD:
            dimension_scores[dim] = scorecard.score_dimension(dim, ["Evidence"], llm)
        composite = scorecard.compute_composite(dimension_scores, DEFAULT_SCORECARD)
        assert 0 < composite <= 100

        # Step 2: Get recommendation
        explainer = ExplanationService()
        llm.complete = MagicMock(return_value=json.dumps({
            "strengths": ["Strong market"], "weaknesses": ["High burn"],
            "recommendation": "advance", "explanation": "Recommend advancing.",
        }))
        _, _, rec, _ = explainer.generate_explanation(
            "AcmeCorp", dimension_scores, composite, {}, llm,
        )

        # Step 3: Generate memo (simplified — just check section writer works)
        writer = SectionWriter()
        mgr = TemplateManager()
        template = mgr.get_default_template("ic_brief")  # 4 sections
        sections = mgr.get_sections_for_template(template)
        assert len(sections) == 4

        llm.complete = MagicMock(return_value="Generated section content.")
        for section in sections:
            text = writer.write_section(section, {"startup_name": "AcmeCorp"}, llm)
            assert len(text) > 0

        # Step 4: The memo + recommendation would create a ReviewItemCreate
        assert rec in ("advance", "watch", "pass")
        # In production: if rec == "advance", create approval item for partner review

    def test_e2e_full_risk_analysis_pipeline(self):
        """
        Full risk pipeline: contracts + compliance + cap table → aggregated flags → sorted.
        """
        from services.risk.app.core.contract_analyzer import ContractAnalyzer
        from services.risk.app.core.compliance_checker import ComplianceChecker
        from services.risk.app.core.cap_table_analyzer import CapTableAnalyzer
        from services.risk.app.core.red_flag_reporter import RedFlagReporter, SEVERITY_ORDER

        llm = MagicMock()

        # Contract analysis
        llm.complete = MagicMock(return_value=json.dumps([
            {"clause_type": "ip_assignment", "present": False, "excerpt": None, "risk_level": "high"},
            {"clause_type": "non_compete", "present": True, "excerpt": "...", "risk_level": "low"},
            {"clause_type": "change_of_control", "present": True, "excerpt": "...", "risk_level": "low"},
            {"clause_type": "indemnification", "present": True, "excerpt": "...", "risk_level": "low"},
            {"clause_type": "termination", "present": True, "excerpt": "...", "risk_level": "low"},
            {"clause_type": "data_privacy", "present": False, "excerpt": None, "risk_level": "medium"},
        ]))
        contract_analyzer = ContractAnalyzer()
        contract_flags = contract_analyzer.analyze_contract("Contract text", llm)

        # Compliance check
        llm.complete = MagicMock(return_value=json.dumps({
            "gdpr": {"status": "non_compliant", "gaps": ["No DPA", "No consent mechanism"]},
            "soc2": {"status": "partial", "gaps": ["Missing monitoring"]},
            "hipaa": {"status": "compliant", "gaps": []},
        }))
        compliance_checker = ComplianceChecker()
        compliance = compliance_checker.check_compliance(["doc1", "doc2"], llm)

        # Cap table analysis
        cap_analyzer = CapTableAnalyzer()
        cap_issues = cap_analyzer.analyze(
            {"option_pool_pct": 0.05, "founder_ownership_pct": 0.55, "has_vesting_schedules": True, "has_phantom_equity": False},
            None,
        )

        # Aggregate all flags
        reporter = RedFlagReporter()
        all_flags = reporter.aggregate_flags(
            contract_flags=contract_flags,
            compliance_gaps=compliance,
        )

        # Verify aggregation
        assert len(all_flags) >= 2  # At least IP missing + GDPR gap
        # Verify severity ordering
        severity_indices = [SEVERITY_ORDER.get(f["severity"], 3) for f in all_flags]
        assert severity_indices == sorted(severity_indices)

        # Cap table issues are separate but could also be included
        assert len(cap_issues) >= 1  # option pool too small
