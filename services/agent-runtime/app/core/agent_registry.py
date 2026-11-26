"""Registry for agent definitions used in workflow orchestration."""


from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import AgentDefinition


_DEFAULT_AGENTS: list[dict] = [
    {
        "name": "intake_agent",
        "description": "Ingests startup data from pitch decks, websites, and forms. Normalises into structured entities.",
        "capabilities": ["document_parsing", "entity_extraction", "data_normalisation"],
        "tools": ["rag_retrieve", "web_search"],
        "max_tool_calls": 30,
        "token_budget": 80000,
    },
    {
        "name": "research_agent",
        "description": "Deep-dives into a startup's market, competitors, and team background.",
        "capabilities": ["web_research", "competitor_analysis", "team_profiling"],
        "tools": ["web_search", "rag_retrieve", "graph_query"],
        "max_tool_calls": 50,
        "token_budget": 120000,
    },
    {
        "name": "financial_agent",
        "description": "Analyses financial metrics, projects runway, and detects anomalies.",
        "capabilities": ["financial_analysis", "kpi_extraction", "scenario_modelling"],
        "tools": ["financial_analyze", "rag_retrieve"],
        "max_tool_calls": 40,
        "token_budget": 100000,
    },
    {
        "name": "risk_agent",
        "description": "Scans for legal, financial, market, and team risks.",
        "capabilities": ["risk_assessment", "compliance_check", "red_flag_detection"],
        "tools": ["risk_scan", "web_search", "graph_query"],
        "max_tool_calls": 40,
        "token_budget": 100000,
    },
    {
        "name": "memo_writer_agent",
        "description": "Generates investment memos and IC-ready documents from analysis results.",
        "capabilities": ["memo_generation", "report_writing", "scoring_summary"],
        "tools": ["generate_memo", "score_startup", "rag_retrieve"],
        "max_tool_calls": 20,
        "token_budget": 60000,
    },
]


class AgentRegistry:
    """Manages agent definitions: DB-backed with built-in defaults."""

    @staticmethod
    async def list_agents(db: AsyncSession, tenant_id: str) -> list[AgentDefinition]:
        """Return all agent definitions for the given tenant."""
        stmt = select(AgentDefinition).where(AgentDefinition.tenant_id == tenant_id)
        result = await db.execute(stmt)
        return list(result.scalars().all())

    @staticmethod
    async def get_agent(agent_name: str, db: AsyncSession, tenant_id: str) -> AgentDefinition | None:
        """Return a single agent definition by name, or None if not found."""
        stmt = select(AgentDefinition).where(
            AgentDefinition.name == agent_name,
            AgentDefinition.tenant_id == tenant_id,
        )
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    @staticmethod
    def get_default_agents() -> list[dict]:
        """Return the predefined agent configurations (not yet persisted)."""
        return [dict(a) for a in _DEFAULT_AGENTS]
