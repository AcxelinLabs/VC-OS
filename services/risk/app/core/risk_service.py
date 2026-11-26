import uuid
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from shared.llm.guard import BoundGuard
from shared.llm.guard.review import request_review
from shared.utils.logging import get_logger
from shared.web_research import WebSearch

from app.models.risk_assessment import RiskAssessment
from app.models.risk_flag import RiskFlag

from .adverse_event_detector import AdverseEventDetector
from .cap_table_analyzer import CapTableAnalyzer
from .compliance_checker import ComplianceChecker
from .contract_analyzer import ContractAnalyzer
from .red_flag_reporter import RedFlagReporter

logger = get_logger(__name__)


class RiskService:
    """Orchestrates all risk analysis components."""

    def __init__(self) -> None:
        self.contract_analyzer = ContractAnalyzer()
        self.compliance_checker = ComplianceChecker()
        self.adverse_event_detector = AdverseEventDetector()
        self.cap_table_analyzer = CapTableAnalyzer()
        self.red_flag_reporter = RedFlagReporter()

    async def analyze(
        self,
        startup_id: str,
        tenant_id: str,
        documents_text: list[str],
        cap_table_data: dict | None,
        db: AsyncSession,
        llm: BoundGuard,
        assessed_by: str = "system",
        founder_names: list[str] | None = None,
        search_client=None,
    ) -> RiskAssessment:
        """Run full risk analysis for a startup.

        Orchestrates contract analysis, compliance checking, adverse event
        screening, and cap table analysis. Aggregates results via RedFlagReporter
        and persists to database.

        Args:
            startup_id: UUID of the startup being assessed.
            tenant_id: Tenant ID for row-level isolation.
            documents_text: List of document texts (contracts, policies, etc.).
            cap_table_data: Cap table data dict (or None).
            db: Async database session.
            llm: guard bound to the caller's tenant (F02); all model calls go through it.
            assessed_by: User ID or "system".
            founder_names: List of founder/company names for adverse screening.
            search_client: HTTP client for web searches (adverse events).

        Returns:
            Persisted RiskAssessment model instance.
        """
        sid = uuid.UUID(startup_id)

        # Create in-progress assessment
        assessment = RiskAssessment(
            tenant_id=tenant_id,
            startup_id=sid,
            status="in_progress",
            assessed_by=assessed_by,
            risk_flags_json=[],
        )
        db.add(assessment)
        await db.flush()

        try:
            # 1. Contract analysis
            contract_flags = []
            for i, doc_text in enumerate(documents_text):
                flags = self.contract_analyzer.analyze_contract(doc_text, llm, ref=f"doc-{i}")
                contract_flags.extend(flags)

            # 2. Compliance check
            compliance_result = self.compliance_checker.check_compliance(
                documents_text, llm
            )

            # 3. Adverse event screening — runs whenever names are given (F28-T11: the API
            # previously never passed a search client, so this step never ran). If web search
            # is unavailable the assessment fails with WebSearchUnavailable (never "clean").
            adverse_events = []
            if founder_names:
                adverse_events = await self.adverse_event_detector.screen(
                    founder_names, search_client or WebSearch(purpose="risk.adverse_events"), llm
                )

            # 4. Cap table analysis
            cap_table_issues = []
            if cap_table_data:
                cap_table_issues = self.cap_table_analyzer.analyze(cap_table_data)

            # 5. Aggregate all flags
            all_flags = self.red_flag_reporter.aggregate_flags(
                contract_flags=contract_flags,
                compliance_gaps=compliance_result,
                adverse_events=adverse_events,
                financial_anomalies=[
                    {
                        "anomaly_type": issue["issue_type"],
                        "severity": issue["severity"],
                        "description": issue["description"],
                    }
                    for issue in cap_table_issues
                ],
            )

            # 6. Determine overall risk level
            overall_risk = self._compute_overall_risk(all_flags)

            # 7. Update assessment
            assessment.status = "completed"
            assessment.overall_risk_level = overall_risk
            assessment.risk_flags_json = all_flags
            assessment.compliance_checklist_json = compliance_result
            assessment.contract_analysis_json = contract_flags
            assessment.completed_at = datetime.utcnow()
            # F02-NR-03: guard findings (content-free codes) and the review flag
            assessment.review_required = llm.review_required
            assessment.guard_flags_json = llm.codes()

            # 8. Persist individual risk flags
            for flag_data in all_flags:
                risk_flag = RiskFlag(
                    tenant_id=tenant_id,
                    assessment_id=assessment.id,
                    startup_id=sid,
                    flag_type=flag_data["flag_type"],
                    severity=flag_data["severity"],
                    title=flag_data["title"],
                    description=flag_data["description"],
                    source_document=flag_data.get("source"),
                    remediation=flag_data.get("remediation"),
                    resolved=False,
                )
                db.add(risk_flag)

            await db.flush()
            try:
                await request_review(llm, entity_type="risk_assessment", entity_id=assessment.id)
            except Exception as exc:  # noqa: BLE001 — flag is persisted; publish can be retried
                logger.error("guard_review_publish_failed", error_type=type(exc).__name__)
            logger.info(
                "Risk assessment completed for startup %s: %s (%d flags)",
                startup_id,
                overall_risk,
                len(all_flags),
            )

        except Exception:
            logger.exception("Risk assessment failed for startup %s", startup_id)
            assessment.status = "failed"
            await db.flush()
            raise

        return assessment

    def _compute_overall_risk(self, flags: list[dict]) -> str:
        """Determine overall risk level from aggregated flags."""
        if not flags:
            return "low"

        severities = [f.get("severity", "low") for f in flags]

        if "critical" in severities:
            return "critical"

        high_count = severities.count("high")
        if high_count >= 2:
            return "critical"
        if high_count == 1:
            return "high"

        medium_count = severities.count("medium")
        if medium_count >= 3:
            return "high"
        if medium_count >= 1:
            return "medium"

        return "low"
