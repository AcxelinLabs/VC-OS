import uuid
from datetime import date, datetime

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.llm.guard import BoundGuard
from shared.llm.guard.review import request_review
from shared.utils.logging import get_logger

from .anomaly_detector import AnomalyDetector
from .financial_parser import FinancialParser
from .kpi_extractor import KPIExtractor
from .scenario_analyzer import RunwayScenario, ScenarioAnalyzer


logger = get_logger(__name__)


class FinanceService:
    def __init__(self) -> None:
        self.parser = FinancialParser()
        self.kpi_extractor = KPIExtractor()
        self.anomaly_detector = AnomalyDetector()
        self.scenario_analyzer = ScenarioAnalyzer()

    async def analyze(
        self,
        startup_id: str,
        document_text: str,
        tenant_id: str,
        source_document_id: str | None,
        db: AsyncSession,
        llm: BoundGuard,
    ):
        from app.models.financial_anomaly import FinancialAnomaly
        from app.models.financial_snapshot import FinancialSnapshot

        # 1. Parse financials
        parsed = self.parser.parse(document_text, llm)

        # 2. Compute derived KPIs
        derived = self.kpi_extractor.compute_derived_kpis(parsed)
        all_kpis = self.kpi_extractor.normalize_kpis(parsed, derived)

        # 3. Load previous snapshot
        prev_stmt = (
            select(FinancialSnapshot)
            .where(
                FinancialSnapshot.startup_id == uuid.UUID(startup_id),
                FinancialSnapshot.tenant_id == tenant_id,
            )
            .order_by(desc(FinancialSnapshot.created_at))
            .limit(1)
        )
        prev_result = await db.execute(prev_stmt)
        prev_snapshot = prev_result.scalar_one_or_none()
        prev_kpis = prev_snapshot.raw_kpis_json if prev_snapshot else None

        # 4. Detect anomalies
        anomaly_results = self.anomaly_detector.detect(all_kpis, prev_kpis)

        # 5. Save snapshot
        snapshot = FinancialSnapshot(
            tenant_id=tenant_id,
            startup_id=uuid.UUID(startup_id),
            snapshot_date=date.today(),
            arr=parsed.arr,
            mrr=parsed.mrr,
            burn_rate=parsed.burn_rate,
            runway_months=derived.get("runway_months"),
            cash_on_hand=parsed.cash_on_hand,
            cac=parsed.cac,
            ltv=parsed.ltv,
            ltv_cac_ratio=derived.get("ltv_cac_ratio"),
            gross_margin=parsed.gross_margin_pct,
            net_revenue_retention=parsed.net_revenue_retention,
            churn_rate=parsed.churn_rate_pct,
            burn_multiple=derived.get("burn_multiple"),
            headcount=parsed.headcount,
            raw_kpis_json=all_kpis,
            source_document_id=uuid.UUID(source_document_id) if source_document_id else None,
            review_required=llm.review_required,
            guard_flags_json=llm.codes(),
        )
        db.add(snapshot)
        await db.flush()

        # 6. Save anomalies
        db_anomalies = []
        for a in anomaly_results:
            anomaly = FinancialAnomaly(
                tenant_id=tenant_id,
                startup_id=uuid.UUID(startup_id),
                snapshot_id=snapshot.id,
                anomaly_type=a.anomaly_type,
                severity=a.severity,
                description=a.description,
                metric_name=a.metric_name,
                expected_value=a.expected_value,
                actual_value=a.actual_value,
                detected_at=datetime.utcnow(),
            )
            db.add(anomaly)
            db_anomalies.append(anomaly)
        await db.flush()
        try:
            await request_review(llm, entity_type="financial_snapshot", entity_id=snapshot.id)
        except Exception as exc:  # noqa: BLE001 — flag persisted; publish can be retried
            logger.error("guard_review_publish_failed", error_type=type(exc).__name__)

        return snapshot, db_anomalies

    async def get_runway_scenarios(
        self,
        startup_id: str,
        tenant_id: str,
        db: AsyncSession,
    ) -> list[RunwayScenario]:
        from app.models.financial_snapshot import FinancialSnapshot

        stmt = (
            select(FinancialSnapshot)
            .where(
                FinancialSnapshot.startup_id == uuid.UUID(startup_id),
                FinancialSnapshot.tenant_id == tenant_id,
            )
            .order_by(desc(FinancialSnapshot.created_at))
            .limit(1)
        )
        result = await db.execute(stmt)
        snapshot = result.scalar_one_or_none()
        if not snapshot or not snapshot.cash_on_hand or not snapshot.burn_rate:
            return []
        return self.scenario_analyzer.analyze_runway(
            snapshot.cash_on_hand, snapshot.burn_rate, snapshot.arr
        )
