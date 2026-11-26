"""Workflow implementations (specs F02-T10).

Every service call goes through :class:`app.core.agent_guard.AgentCaller` (fixed service
URLs, per-workflow allow-list, caller-token forwarding, privileged-action block, tracing).

Rewritten 2026-11-19: the previous handlers called endpoints that do not exist in VC-OS
(``/v1/entity/{id}/resolve``, ``/v1/screening/{id}/risk-scan``, ``/v1/market-intel/scan``,
``/v1/ingestion/ingest`` …) at a base URL taken from the request, sent no Authorization header,
and posted placeholder text ("full diligence run") to the financial extractor. Ingestion and
entity resolution are event-driven (Kafka) and are not workflow steps.

Each workflow type has a typed config (unknown keys are rejected, e.g. ``service_base_url``).
"""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.core.agent_guard import AgentCaller


class _Config(BaseModel):
    model_config = ConfigDict(extra="forbid")


class StartupIntakeConfig(_Config):
    startup_name: str = Field(min_length=1, max_length=255)
    template_type: Literal["ic_brief", "full_memo"] = "ic_brief"


class CompanyContextConfig(_Config):
    startup_name: str = Field(min_length=1, max_length=255)
    sector: str = Field(min_length=1, max_length=255)
    stage: str = Field(min_length=1, max_length=64)
    description: str = Field(default="", max_length=4000)


class FullDiligenceConfig(CompanyContextConfig):
    template_type: Literal["ic_brief", "full_memo"] = "full_memo"


class PortfolioHealthConfig(_Config):
    pass


class MarketScanConfig(CompanyContextConfig):
    pass


CONFIG_MODELS: dict[str, type[_Config]] = {
    "startup_intake": StartupIntakeConfig,
    "full_diligence": FullDiligenceConfig,
    "portfolio_health": PortfolioHealthConfig,
    "market_scan": MarketScanConfig,
}


async def startup_intake_workflow(startup_id: UUID, config: StartupIntakeConfig, caller: AgentCaller) -> dict:
    """Score the startup → draft a memo (documents are already ingested and indexed by events)."""
    sid = {"startup_id": startup_id}
    score = await caller.call("screening.score", "screening_agent", 0, path_params=sid, json_body={})
    memo = await caller.call("memo.generate", "memo_writer_agent", 1, json_body={
        "startup_id": str(startup_id), "startup_name": config.startup_name, "template_type": config.template_type})
    return {"steps_completed": 2, "score": score, "memo": memo}


async def full_diligence_workflow(startup_id: UUID, config: FullDiligenceConfig, caller: AgentCaller) -> dict:
    """Market analysis → financial KPIs and anomalies → risk flags → scorecard → IC memo."""
    sid = {"startup_id": startup_id}
    market = await caller.call("market.analyze", "research_agent", 0, path_params=sid, json_body={
        "startup_name": config.startup_name, "sector": config.sector, "stage": config.stage,
        "description": config.description})
    kpis = await caller.call("financial.kpis", "financial_agent", 1, path_params=sid)
    anomalies = await caller.call("financial.anomalies", "financial_agent", 2, path_params=sid)
    risk = await caller.call("risk.flags", "risk_agent", 3, path_params=sid)
    scorecard = await caller.call("screening.scorecard", "screening_agent", 4, path_params=sid)
    memo = await caller.call("memo.generate", "memo_writer_agent", 5, json_body={
        "startup_id": str(startup_id), "startup_name": config.startup_name, "template_type": config.template_type})
    return {"steps_completed": 6, "market": market, "kpis": kpis, "anomalies": anomalies, "risk": risk,
            "scorecard": scorecard, "memo": memo}


async def portfolio_health_workflow(startup_id: UUID, config: PortfolioHealthConfig, caller: AgentCaller) -> dict:
    """KPIs → anomalies → runway → health score (read-only)."""
    sid = {"startup_id": startup_id}
    kpis = await caller.call("financial.kpis", "financial_agent", 0, path_params=sid)
    anomalies = await caller.call("financial.anomalies", "risk_agent", 1, path_params=sid)
    runway = await caller.call("financial.runway", "financial_agent", 2, path_params=sid)
    health = await caller.call("portfolio.health", "portfolio_agent", 3, path_params=sid)
    return {"steps_completed": 4, "kpis": kpis, "anomalies": anomalies, "runway": runway, "health": health}


async def market_scan_workflow(startup_id: UUID, config: MarketScanConfig, caller: AgentCaller) -> dict:
    """Market analysis (web search through F28) → competitors → trends → peers."""
    sid = {"startup_id": startup_id}
    analysis = await caller.call("market.analyze", "research_agent", 0, path_params=sid, json_body={
        "startup_name": config.startup_name, "sector": config.sector, "stage": config.stage,
        "description": config.description})
    competitors = await caller.call("market.competitors", "research_agent", 1, path_params=sid)
    trends = await caller.call("market.trends", "research_agent", 2, path_params=sid)
    peers = await caller.call("market.peers", "research_agent", 3, path_params=sid)
    return {"steps_completed": 4, "analysis": analysis, "competitors": competitors, "trends": trends,
            "peers": peers}
