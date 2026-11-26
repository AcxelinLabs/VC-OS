"""Tests for the tool registry."""

from app.core.tool_registry import ToolRegistry


class TestToolRegistry:
    def test_list_tools_returns_all_tools(self):
        tools = ToolRegistry.list_tools()
        assert isinstance(tools, list)
        assert len(tools) == 7
        names = {t["name"] for t in tools}
        assert names == {
            "rag_retrieve",
            "web_search",
            "financial_analyze",
            "graph_query",
            "score_startup",
            "generate_memo",
            "risk_scan",
        }

    def test_each_tool_has_required_fields(self):
        for tool in ToolRegistry.list_tools():
            assert "name" in tool
            assert "description" in tool
            assert "parameters" in tool
            assert isinstance(tool["description"], str)
            assert isinstance(tool["parameters"], dict)

    def test_get_tool_returns_matching_tool(self):
        tool = ToolRegistry.get_tool("rag_retrieve")
        assert tool is not None
        assert tool["name"] == "rag_retrieve"

    def test_get_tool_returns_none_for_unknown(self):
        tool = ToolRegistry.get_tool("nonexistent_tool")
        assert tool is None

    def test_list_tools_returns_copies(self):
        tools1 = ToolRegistry.list_tools()
        tools2 = ToolRegistry.list_tools()
        assert tools1 is not tools2

    def test_get_tool_returns_copy(self):
        tool = ToolRegistry.get_tool("web_search")
        tool["name"] = "modified"
        original = ToolRegistry.get_tool("web_search")
        assert original["name"] == "web_search"
