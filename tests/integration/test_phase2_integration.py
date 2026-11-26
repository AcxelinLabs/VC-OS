"""
Phase 2 Integration Tests
=========================
Tests the end-to-end flow across Projects E (Screening), F (Market Intel),
G (Financial), H (Memo).

Flow under test:
  Startup scored (E) using RAG evidence (C)
    → Market analysis (F) enriches graph (B) with competitors
    → Financial analysis (G) extracts KPIs and detects anomalies
    → Memo generator (H) assembles outputs from E + F + G + C

These tests mock external AI calls (Ollama, Claude) and HTTP service calls.
"""
import json
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


# ─── Helpers ──────────────────────────────────────────────────────────────────

TENANT_ID = "test-tenant-phase2"
STARTUP_NAME = "AcmeCorp"
STARTUP_ID = uuid.uuid4()


def make_mock_startup(**overrides):
    """Create a mock Startup ORM-style object."""
    startup = MagicMock()
    startup.id = overrides.get("id", STARTUP_ID)
    startup.tenant_id = overrides.get("tenant_id", TENANT_ID)
    startup.name = overrides.get("name", STARTUP_NAME)
    startup.sector = overrides.get("sector", "AI / Machine Learning")
    startup.stage = overrides.get("stage", "series_a")
    startup.geo = overrides.get("geo", "north_america")
    startup.description = overrides.get("description", "AI-powered supply chain platform")
    return startup


def make_mock_llm(responses: dict[str, str] | None = None):
    """Create a mock LLM router returning canned responses per task type."""
    llm = MagicMock()
    if responses:
        def _complete(task_type, prompt, **kwargs):
            return responses.get(str(task_type), "N/A")
        llm.complete = MagicMock(side_effect=_complete)
    else:
        llm.complete = MagicMock(return_value="N/A")
    return llm


def make_rag_chunks(n: int = 3) -> list[dict]:
    """Create fake RAG chunk dicts for citation testing."""
    snippets = [
        "AcmeCorp is an AI-powered supply chain platform serving enterprise customers.",
        "Total addressable market is estimated at $45B globally with 15% CAGR.",
        "AcmeCorp reported $2.4M ARR with 20% month-over-month growth.",
    ]
    return [
        {
            "text": snippets[i % len(snippets)],
            "document_name": f"acmecorp_doc_{i}.pdf",
            "chunk_id": str(uuid.uuid4()),
            "page_number": i + 1,
        }
        for i in range(n)
    ]


# ─── Test Group 1: Screening Service (Project E) ────────────────────────────

class TestScreeningIntegration:
    """Tests scorecard, rules engine, and explanation generation."""

    def test_scorecard_composite_full_marks_equals_100(self):
        from services.screening.app.core.scorecard_engine import (
            DEFAULT_SCORECARD,
            ScorecardEngine,
        )

        engine = ScorecardEngine()
        # Give full marks on every dimension
        dimension_scores = {dim: cfg["max_score"] for dim, cfg in DEFAULT_SCORECARD.items()}
        composite = engine.compute_composite(dimension_scores, DEFAULT_SCORECARD)
        assert composite == 100.0

    def test_scorecard_zero_scores_equals_0(self):
        from services.screening.app.core.scorecard_engine import (
            DEFAULT_SCORECARD,
            ScorecardEngine,
        )

        engine = ScorecardEngine()
        dimension_scores = {dim: 0.0 for dim in DEFAULT_SCORECARD}
        composite = engine.compute_composite(dimension_scores, DEFAULT_SCORECARD)
        assert composite == 0.0

    def test_scorecard_partial_scores_between_0_and_100(self):
        from services.screening.app.core.scorecard_engine import (
            DEFAULT_SCORECARD,
            ScorecardEngine,
        )

        engine = ScorecardEngine()
        dimension_scores = {
            "market_size": 15.0,
            "founder_quality": 12.0,
            "traction": 10.0,
            "product_maturity": 8.0,
            "defensibility": 5.0,
            "gtm_clarity": 6.0,
            "team_completeness": 7.0,
        }
        composite = engine.compute_composite(dimension_scores, DEFAULT_SCORECARD)
        assert 0.0 < composite < 100.0

    def test_score_dimension_uses_llm_and_clamps(self):
        from services.screening.app.core.scorecard_engine import ScorecardEngine

        engine = ScorecardEngine()
        llm = MagicMock()
        llm.complete = MagicMock(return_value="15.5")
        score = engine.score_dimension(
            "market_size", ["TAM is $45B"], llm, max_score=20.0
        )
        assert 0.0 <= score <= 20.0
        assert score == 15.5

    def test_score_dimension_clamps_above_max(self):
        from services.screening.app.core.scorecard_engine import ScorecardEngine

        engine = ScorecardEngine()
        llm = MagicMock()
        llm.complete = MagicMock(return_value="99")
        score = engine.score_dimension(
            "market_size", ["TAM is huge"], llm, max_score=20.0
        )
        assert score == 20.0  # clamped to max

    def test_score_dimension_no_signals_returns_zero(self):
        from services.screening.app.core.scorecard_engine import ScorecardEngine

        engine = ScorecardEngine()
        llm = MagicMock()
        score = engine.score_dimension("market_size", [], llm, max_score=20.0)
        assert score == 0.0
        llm.complete.assert_not_called()

    def test_rules_engine_passes_matching_thesis(self):
        from services.screening.app.core.rules_engine import RulesEngine, ThesisFilter

        engine = RulesEngine()
        startup = make_mock_startup(
            sector="ai / machine learning", stage="series_a", geo="north_america"
        )
        filters = ThesisFilter(
            allowed_sectors=["ai / machine learning"],
            allowed_stages=["series_a", "series_b"],
            allowed_geos=["north_america"],
        )
        assert engine.passes_thesis(startup, filters) is True

    def test_rules_engine_rejects_wrong_sector(self):
        from services.screening.app.core.rules_engine import RulesEngine, ThesisFilter

        engine = RulesEngine()
        startup = make_mock_startup(sector="biotech")
        filters = ThesisFilter(allowed_sectors=["fintech", "ai / machine learning"])
        assert engine.passes_thesis(startup, filters) is False

    def test_rules_engine_disqualification_reason(self):
        from services.screening.app.core.rules_engine import RulesEngine, ThesisFilter

        engine = RulesEngine()
        startup = make_mock_startup(stage="seed")
        filters = ThesisFilter(allowed_stages=["series_a", "series_b"])
        reason = engine.get_disqualification_reason(startup, filters)
        assert reason is not None
        assert "seed" in reason.lower() or "stage" in reason.lower()

    def test_explanation_rule_based_fallback(self):
        from services.screening.app.core.explanation_service import ExplanationService

        service = ExplanationService()
        llm = MagicMock()
        llm.complete = MagicMock(side_effect=Exception("LLM unavailable"))

        strengths, weaknesses, rec, explanation = service.generate_explanation(
            startup_name="AcmeCorp",
            dimension_scores={"market_size": 18.0, "traction": 12.0},
            composite_score=75.0,
            signals={"market_size": ["TAM $45B"]},
            llm=llm,
        )
        assert rec == "advance"  # 75 >= 70
        assert len(strengths) > 0
        assert "AcmeCorp" in explanation

    def test_explanation_recommendation_from_score_thresholds(self):
        from services.screening.app.core.explanation_service import ExplanationService

        assert ExplanationService._recommendation_from_score(80) == "advance"
        assert ExplanationService._recommendation_from_score(55) == "watch"
        assert ExplanationService._recommendation_from_score(30) == "pass"


# ─── Test Group 2: Market Intel (Project F) ──────────────────────────────────

class TestMarketIntelIntegration:
    """Tests competitor extraction and deduplication."""

    def test_extract_competitors_from_text(self):
        from services.market_intel.app.core.competitor_extractor import CompetitorExtractor

        extractor = CompetitorExtractor()
        llm = MagicMock()
        llm.complete = MagicMock(return_value=json.dumps([
            {"name": "RivalCo", "relationship": "direct", "description": "Direct competitor in supply chain AI"},
            {"name": "BigLogistics", "relationship": "adjacent", "description": "Large logistics platform"},
        ]))

        competitors = extractor.extract_from_text(
            "AcmeCorp competes with RivalCo and BigLogistics in the supply chain space.",
            startup_name="AcmeCorp",
            llm=llm,
        )
        assert len(competitors) == 2
        names = {c["name"] for c in competitors}
        assert "RivalCo" in names
        assert "BigLogistics" in names
        assert competitors[0]["relationship"] in ("direct", "adjacent", "indirect")

    def test_extract_competitors_deduplicates(self):
        from services.market_intel.app.core.competitor_extractor import CompetitorExtractor

        extractor = CompetitorExtractor()
        llm = MagicMock()
        llm.complete = MagicMock(return_value=json.dumps([
            {"name": "RivalCo", "relationship": "direct", "description": "First mention"},
            {"name": "rivalco", "relationship": "indirect", "description": "Duplicate"},
            {"name": "NewCo", "relationship": "adjacent", "description": "Another"},
        ]))

        competitors = extractor.extract_from_text(
            "Some text", startup_name="AcmeCorp", llm=llm
        )
        assert len(competitors) == 2  # RivalCo deduped

    def test_extract_competitors_empty_text_returns_empty(self):
        from services.market_intel.app.core.competitor_extractor import CompetitorExtractor

        extractor = CompetitorExtractor()
        llm = MagicMock()
        competitors = extractor.extract_from_text("", startup_name="AcmeCorp", llm=llm)
        assert competitors == []
        llm.complete.assert_not_called()

    def test_extract_competitors_handles_malformed_json(self):
        from services.market_intel.app.core.competitor_extractor import CompetitorExtractor

        extractor = CompetitorExtractor()
        llm = MagicMock()
        llm.complete = MagicMock(return_value="Sorry, I can't extract competitors from this.")

        competitors = extractor.extract_from_text(
            "Some text about competitors.", startup_name="AcmeCorp", llm=llm
        )
        assert competitors == []

    def test_normalise_relationship_defaults_to_indirect(self):
        from services.market_intel.app.core.competitor_extractor import _normalise_relationship

        assert _normalise_relationship("direct") == "direct"
        assert _normalise_relationship("ADJACENT") == "adjacent"
        assert _normalise_relationship("unknown") == "indirect"
        assert _normalise_relationship(None) == "indirect"


# ─── Test Group 3: Financial Service (Project G) ─────────────────────────────

class TestFinancialIntegration:
    """Tests financial parsing, KPI extraction, anomaly detection, and scenarios."""

    def test_financial_parser_extracts_kpis(self):
        from services.financial.app.core.financial_parser import FinancialParser

        parser = FinancialParser()
        llm = MagicMock()
        llm.complete = MagicMock(return_value=json.dumps({
            "arr": 2_400_000, "mrr": 200_000, "burn_rate": 180_000,
            "cash_on_hand": 1_800_000, "cac": 8_500, "ltv": 120_000,
            "gross_margin_pct": 72.0, "net_revenue_retention": 115.0,
            "churn_rate_pct": 3.2, "headcount": 45, "period": "Q1 2024",
        }))

        result = parser.parse("Financial report text", llm)
        assert result.arr == 2_400_000
        assert result.burn_rate == 180_000
        assert result.cac == 8_500
        assert result.period == "Q1 2024"

    def test_financial_parser_normalizes_currency_strings(self):
        from services.financial.app.core.financial_parser import (
            normalize_currency_string,
        )

        assert normalize_currency_string("$2.4M") == 2_400_000.0
        assert normalize_currency_string("180K") == 180_000.0
        assert normalize_currency_string("1.2B") == 1_200_000_000.0
        assert normalize_currency_string("$1,200,000") == 1_200_000.0
        assert normalize_currency_string("N/A") is None

    def test_kpi_extractor_derived_metrics(self):
        from services.financial.app.core.financial_parser import ParsedFinancials
        from services.financial.app.core.kpi_extractor import KPIExtractor

        extractor = KPIExtractor()
        parsed = ParsedFinancials(
            cash_on_hand=1_800_000, burn_rate=180_000,
            ltv=100_000, cac=8_500,
        )
        result = extractor.compute_derived_kpis(parsed, new_arr_added=50_000)
        assert result["runway_months"] == 10.0
        assert abs(result["ltv_cac_ratio"] - 11.76) < 0.01
        assert result["burn_multiple"] == 3.6

    def test_kpi_extractor_handles_zero_denominators(self):
        from services.financial.app.core.financial_parser import ParsedFinancials
        from services.financial.app.core.kpi_extractor import KPIExtractor

        extractor = KPIExtractor()
        parsed = ParsedFinancials(cash_on_hand=1_000_000, burn_rate=0, ltv=100_000, cac=0)
        result = extractor.compute_derived_kpis(parsed)
        assert result["runway_months"] is None
        assert result["ltv_cac_ratio"] is None
        assert result["burn_multiple"] is None

    def test_anomaly_detector_flags_critical_runway(self):
        from services.financial.app.core.anomaly_detector import AnomalyDetector

        detector = AnomalyDetector()
        anomalies = detector.detect({"runway_months": 4.0})
        assert len(anomalies) == 1
        assert anomalies[0].anomaly_type == "runway_critical"
        assert anomalies[0].severity == "critical"

    def test_anomaly_detector_flags_burn_spike(self):
        from services.financial.app.core.anomaly_detector import AnomalyDetector

        detector = AnomalyDetector()
        anomalies = detector.detect(
            {"burn_rate": 250_000},
            {"burn_rate": 180_000},
        )
        burn_spikes = [a for a in anomalies if a.anomaly_type == "burn_spike"]
        assert len(burn_spikes) == 1
        assert burn_spikes[0].severity == "high"

    def test_anomaly_detector_no_anomalies_on_healthy_metrics(self):
        from services.financial.app.core.anomaly_detector import AnomalyDetector

        detector = AnomalyDetector()
        anomalies = detector.detect(
            {"runway_months": 18.0, "burn_rate": 180_000, "arr": 2_400_000, "cac": 8_500, "churn_rate_pct": 3.0},
            {"burn_rate": 175_000, "arr": 2_200_000, "cac": 8_200, "churn_rate_pct": 2.8},
        )
        assert len(anomalies) == 0

    def test_scenario_analyzer_returns_three_scenarios(self):
        from services.financial.app.core.scenario_analyzer import ScenarioAnalyzer

        analyzer = ScenarioAnalyzer()
        scenarios = analyzer.analyze_runway(1_800_000, 180_000)
        assert len(scenarios) == 3
        names = {s.name for s in scenarios}
        assert names == {"base", "optimistic", "pessimistic"}

    def test_scenario_analyzer_ordering(self):
        from services.financial.app.core.scenario_analyzer import ScenarioAnalyzer

        analyzer = ScenarioAnalyzer()
        scenarios = analyzer.analyze_runway(1_800_000, 180_000)
        by_name = {s.name: s for s in scenarios}
        assert by_name["pessimistic"].runway_months <= by_name["base"].runway_months
        assert by_name["optimistic"].runway_months >= by_name["base"].runway_months


# ─── Test Group 4: Memo Generator (Project H) ───────────────────────────────

class TestMemoIntegration:
    """Tests memo section writing, citations, and template management."""

    def test_section_writer_generates_section(self):
        from services.memo.app.core.section_writer import SectionWriter

        writer = SectionWriter()
        llm = MagicMock()
        llm.complete = MagicMock(
            return_value="AcmeCorp is an AI-powered supply chain platform founded in 2022."
        )

        result = writer.write_section(
            section_name="company_overview",
            context={
                "startup_name": "AcmeCorp",
                "rag_evidence": "AcmeCorp builds AI tools for supply chain.",
            },
            llm=llm,
        )
        assert "AcmeCorp" in result
        llm.complete.assert_called_once()

    def test_section_writer_recommendation_uses_opus(self):
        from services.memo.app.core.section_writer import SectionWriter
        from shared.llm.client import TaskType

        writer = SectionWriter()
        llm = MagicMock()
        llm.complete = MagicMock(return_value="Recommend advance.")

        writer.write_section(
            section_name="recommendation",
            context={"startup_name": "AcmeCorp"},
            llm=llm,
        )
        call_args = llm.complete.call_args
        assert call_args[0][0] == TaskType.IC_MEMO  # opus task type

    def test_section_writer_handles_unknown_section(self):
        from services.memo.app.core.section_writer import SectionWriter

        writer = SectionWriter()
        llm = MagicMock()
        result = writer.write_section("nonexistent_section", {}, llm)
        assert "no prompt template" in result.lower()
        llm.complete.assert_not_called()

    def test_citation_builder_attaches_citations(self):
        from services.memo.app.core.citation_builder import CitationBuilder

        builder = CitationBuilder(match_threshold=0.2)
        section_text = (
            "AcmeCorp is an AI-powered supply chain platform. "
            "The total addressable market is estimated at $45B. "
            "Revenue has grown to $2.4M ARR."
        )
        chunks = make_rag_chunks(3)
        annotated, citations = builder.attach_citations(section_text, chunks)

        assert len(citations) > 0
        # Annotated text should contain [N] markers
        assert "[1]" in annotated
        # Each citation has required fields
        for c in citations:
            assert c.source_document is not None
            assert c.source_chunk_id is not None
            assert c.confidence > 0

    def test_citation_builder_no_chunks_returns_unchanged(self):
        from services.memo.app.core.citation_builder import CitationBuilder

        builder = CitationBuilder()
        text = "AcmeCorp builds AI tools."
        annotated, citations = builder.attach_citations(text, [])
        assert annotated == text
        assert citations == []

    def test_template_manager_lists_three_templates(self):
        from services.memo.app.core.template_manager import TemplateManager

        mgr = TemplateManager()
        templates = mgr.list_templates()
        assert len(templates) == 3
        types = {t["template_type"] for t in templates}
        assert types == {"full_memo", "partner_note", "ic_brief"}

    def test_template_ic_memo_has_10_sections(self):
        from services.memo.app.core.template_manager import TemplateManager

        mgr = TemplateManager()
        template = mgr.get_default_template("full_memo")
        sections = mgr.get_sections_for_template(template)
        assert len(sections) == 10
        assert sections[0] == "company_overview"
        assert sections[-1] == "recommendation"

    def test_template_partner_note_has_4_sections(self):
        from services.memo.app.core.template_manager import TemplateManager

        mgr = TemplateManager()
        template = mgr.get_default_template("partner_note")
        sections = mgr.get_sections_for_template(template)
        assert len(sections) == 4
        assert "recommendation" in sections


# ─── Test Group 5: Cross-Service (Phase 2 E2E) ──────────────────────────────

class TestPhase2E2E:
    """
    End-to-end flow: scoring + financial analysis + market intel → memo generation.
    Verifies that outputs from E, F, G feed correctly into H.
    """

    def test_e2e_startup_scored_with_financial_kpis_in_memo(self):
        """
        Flow: KPI extraction (G) → scorecard (E) → memo section (H) uses financial data.
        """
        from services.financial.app.core.financial_parser import ParsedFinancials
        from services.financial.app.core.kpi_extractor import KPIExtractor
        from services.screening.app.core.scorecard_engine import (
            DEFAULT_SCORECARD,
            ScorecardEngine,
        )
        from services.memo.app.core.section_writer import SectionWriter

        # Step 1: Extract KPIs
        extractor = KPIExtractor()
        parsed = ParsedFinancials(
            arr=2_400_000, mrr=200_000, burn_rate=180_000,
            cash_on_hand=1_800_000, cac=8_500, ltv=100_000,
        )
        derived = extractor.compute_derived_kpis(parsed, new_arr_added=50_000)
        assert derived["runway_months"] == 10.0
        assert derived["burn_multiple"] == 3.6

        # Step 2: Score startup
        scorecard = ScorecardEngine()
        llm = MagicMock()
        llm.complete = MagicMock(return_value="14")
        dimension_scores = {}
        for dim in DEFAULT_SCORECARD:
            dimension_scores[dim] = scorecard.score_dimension(
                dim, [f"Evidence for {dim}"], llm
            )
        composite = scorecard.compute_composite(dimension_scores, DEFAULT_SCORECARD)
        assert 0 < composite <= 100

        # Step 3: Write memo financials section using KPI data
        writer = SectionWriter()
        llm.complete = MagicMock(
            return_value=(
                "AcmeCorp has $2.4M ARR with a burn rate of $180K/month, "
                "giving a runway of 10 months. Burn multiple is 3.6x."
            )
        )
        financial_data = json.dumps({
            "arr": parsed.arr, "burn_rate": parsed.burn_rate,
            "runway_months": derived["runway_months"],
            "burn_multiple": derived["burn_multiple"],
        })
        section = writer.write_section(
            "financials",
            context={
                "startup_name": "AcmeCorp",
                "financial_data": financial_data,
                "rag_evidence": "Financial statements show strong growth.",
            },
            llm=llm,
        )
        assert "AcmeCorp" in section
        assert "2.4M" in section or "ARR" in section

    def test_e2e_competitor_data_flows_to_memo(self):
        """
        Flow: competitor extraction (F) → memo competition section (H).
        """
        from services.market_intel.app.core.competitor_extractor import CompetitorExtractor
        from services.memo.app.core.section_writer import SectionWriter

        # Step 1: Extract competitors
        extractor = CompetitorExtractor()
        llm = MagicMock()
        llm.complete = MagicMock(return_value=json.dumps([
            {"name": "RivalCo", "relationship": "direct", "description": "Direct competitor"},
            {"name": "BigCorp", "relationship": "adjacent", "description": "Adjacent player"},
        ]))
        competitors = extractor.extract_from_text(
            "AcmeCorp competes with RivalCo and BigCorp.",
            startup_name="AcmeCorp",
            llm=llm,
        )
        assert len(competitors) == 2

        # Step 2: Feed to memo section writer
        writer = SectionWriter()
        market_data = json.dumps({
            "competitors": [c["name"] for c in competitors],
            "competitive_positioning": "Strong AI moat",
        })
        llm.complete = MagicMock(
            return_value=(
                "AcmeCorp faces direct competition from RivalCo and adjacent "
                "competition from BigCorp. However, its AI-first approach provides "
                "a strong technical moat."
            )
        )
        section = writer.write_section(
            "competition",
            context={
                "startup_name": "AcmeCorp",
                "market_data": market_data,
                "rag_evidence": "Competitive landscape analysis.",
            },
            llm=llm,
        )
        assert "RivalCo" in section
        assert "BigCorp" in section

    def test_e2e_anomalies_surface_in_risk_section(self):
        """
        Flow: anomaly detection (G) → memo risks section (H).
        """
        from services.financial.app.core.anomaly_detector import AnomalyDetector
        from services.memo.app.core.section_writer import SectionWriter

        # Step 1: Detect anomalies
        detector = AnomalyDetector()
        anomalies = detector.detect(
            {"runway_months": 4.0, "burn_rate": 250_000},
            {"burn_rate": 180_000},
        )
        assert len(anomalies) >= 2  # runway_critical + burn_spike

        # Step 2: Feed anomalies into memo risk section
        writer = SectionWriter()
        anomaly_text = "\n".join(f"- {a.anomaly_type}: {a.description}" for a in anomalies)
        llm = MagicMock()
        llm.complete = MagicMock(
            return_value=(
                "Critical risks: runway is only 4 months and burn rate has spiked 39%. "
                "Immediate fundraising or cost reduction is essential."
            )
        )
        section = writer.write_section(
            "risks",
            context={
                "startup_name": "AcmeCorp",
                "score_data": anomaly_text,
                "rag_evidence": "Financial analysis flagged concerns.",
            },
            llm=llm,
        )
        assert "runway" in section.lower() or "burn" in section.lower()

    def test_e2e_memo_citations_trace_to_rag_chunks(self):
        """
        Flow: RAG chunks (C) → memo section (H) → citations built and traceable.
        """
        from services.memo.app.core.citation_builder import CitationBuilder
        from services.memo.app.core.section_writer import SectionWriter

        # Step 1: Generate section text
        writer = SectionWriter()
        llm = MagicMock()
        llm.complete = MagicMock(
            return_value=(
                "AcmeCorp is an AI-powered supply chain platform serving enterprise customers. "
                "The total addressable market is estimated at $45B globally. "
                "The company has achieved $2.4M ARR with strong month-over-month growth."
            )
        )
        section = writer.write_section(
            "company_overview",
            context={"startup_name": "AcmeCorp", "rag_evidence": "..."},
            llm=llm,
        )

        # Step 2: Attach citations
        builder = CitationBuilder(match_threshold=0.2)
        chunks = make_rag_chunks(3)
        annotated, citations = builder.attach_citations(section, chunks)

        assert len(citations) >= 1
        # Every citation should point to a real chunk
        chunk_ids = {c["chunk_id"] for c in chunks}
        for citation in citations:
            assert citation.source_chunk_id in chunk_ids
            assert citation.confidence > 0

    def test_e2e_full_memo_all_sections_generated(self):
        """
        Verifies all 10 IC Memo sections can be generated with mock LLM.
        """
        from services.memo.app.core.section_writer import SectionWriter
        from services.memo.app.core.template_manager import TemplateManager

        mgr = TemplateManager()
        template = mgr.get_default_template("full_memo")
        sections_to_write = mgr.get_sections_for_template(template)
        assert len(sections_to_write) == 10

        writer = SectionWriter()
        llm = MagicMock()
        llm.complete = MagicMock(return_value="Generated content for this section.")

        context = {
            "startup_name": "AcmeCorp",
            "rag_evidence": "Evidence from RAG.",
            "score_data": "Composite: 72/100",
            "market_data": "TAM: $45B",
            "financial_data": "ARR: $2.4M, Burn: $180K/mo",
        }

        generated = {}
        for section_name in sections_to_write:
            text = writer.write_section(section_name, context, llm)
            generated[section_name] = text
            assert len(text) > 0

        assert len(generated) == 10
        assert llm.complete.call_count == 10

    def test_e2e_scoring_plus_explanation_pipeline(self):
        """
        Flow: scorecard (E) → explanation (E) → structured output.
        """
        from services.screening.app.core.explanation_service import ExplanationService
        from services.screening.app.core.scorecard_engine import (
            DEFAULT_SCORECARD,
            ScorecardEngine,
        )

        scorecard = ScorecardEngine()
        llm = MagicMock()

        # Score dimensions
        scores_by_dim = {}
        for dim, cfg in DEFAULT_SCORECARD.items():
            llm.complete = MagicMock(return_value=str(cfg["max_score"] * 0.7))
            scores_by_dim[dim] = scorecard.score_dimension(dim, ["Evidence"], llm)

        composite = scorecard.compute_composite(scores_by_dim, DEFAULT_SCORECARD)
        assert 65.0 <= composite <= 75.0  # ~70% of all dimensions

        # Generate explanation
        explainer = ExplanationService()
        llm.complete = MagicMock(return_value=json.dumps({
            "strengths": ["Strong market position", "Experienced team"],
            "weaknesses": ["High burn rate"],
            "recommendation": "advance",
            "explanation": "AcmeCorp shows strong fundamentals.",
        }))

        strengths, weaknesses, rec, explanation = explainer.generate_explanation(
            startup_name="AcmeCorp",
            dimension_scores=scores_by_dim,
            composite_score=composite,
            signals={"market_size": ["TAM $45B"]},
            llm=llm,
        )
        assert rec in ("advance", "watch", "pass")
        assert len(strengths) > 0
        assert "AcmeCorp" in explanation
