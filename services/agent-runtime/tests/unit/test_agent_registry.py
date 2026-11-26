"""Tests for the agent registry."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core.agent_registry import AgentRegistry


class TestAgentRegistryDefaults:
    def test_get_default_agents_returns_list(self):
        defaults = AgentRegistry.get_default_agents()
        assert isinstance(defaults, list)
        assert len(defaults) == 5

    def test_default_agents_have_required_fields(self):
        for agent in AgentRegistry.get_default_agents():
            assert "name" in agent
            assert "description" in agent
            assert "capabilities" in agent
            assert "tools" in agent
            assert "max_tool_calls" in agent
            assert "token_budget" in agent

    def test_default_agent_names(self):
        names = {a["name"] for a in AgentRegistry.get_default_agents()}
        assert names == {
            "intake_agent",
            "research_agent",
            "financial_agent",
            "risk_agent",
            "memo_writer_agent",
        }

    def test_default_agents_returns_copies(self):
        d1 = AgentRegistry.get_default_agents()
        d2 = AgentRegistry.get_default_agents()
        assert d1 is not d2
        d1[0]["name"] = "modified"
        assert AgentRegistry.get_default_agents()[0]["name"] != "modified"


class TestAgentRegistryDB:
    @pytest.mark.asyncio
    async def test_list_agents_queries_db(self):
        mock_db = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = []
        mock_db.execute = AsyncMock(return_value=mock_result)

        agents = await AgentRegistry.list_agents(mock_db, "test-tenant")
        assert agents == []
        mock_db.execute.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_get_agent_returns_none_when_not_found(self):
        mock_db = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_db.execute = AsyncMock(return_value=mock_result)

        agent = await AgentRegistry.get_agent("unknown", mock_db, "test-tenant")
        assert agent is None
