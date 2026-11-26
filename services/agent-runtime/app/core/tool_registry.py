"""Registry of tools available to agents in the VC-OS platform."""

_TOOLS: list[dict] = [
    {
        "name": "rag_retrieve",
        "description": "Retrieve relevant document chunks from the RAG pipeline for a given query.",
        "parameters": {
            "query": {"type": "string", "required": True},
            "top_k": {"type": "integer", "default": 10},
            "filters": {"type": "object", "default": {}},
        },
    },
    {
        "name": "web_search",
        "description": "Search the web for current information about a startup, market, or trend.",
        "parameters": {
            "query": {"type": "string", "required": True},
            "max_results": {"type": "integer", "default": 10},
        },
    },
    {
        "name": "financial_analyze",
        "description": "Run financial analysis on a startup's reported metrics.",
        "parameters": {
            "startup_id": {"type": "string", "required": True},
            "metrics": {"type": "array", "default": []},
        },
    },
    {
        "name": "graph_query",
        "description": "Query the entity knowledge graph for relationships and connections.",
        "parameters": {
            "query": {"type": "string", "required": True},
            "depth": {"type": "integer", "default": 2},
        },
    },
    {
        "name": "score_startup",
        "description": "Compute a composite score for a startup across multiple dimensions.",
        "parameters": {
            "startup_id": {"type": "string", "required": True},
            "dimensions": {"type": "array", "default": ["team", "market", "product", "traction", "financials"]},
        },
    },
    {
        "name": "generate_memo",
        "description": "Generate an investment memo or report document from structured data.",
        "parameters": {
            "startup_id": {"type": "string", "required": True},
            "memo_type": {"type": "string", "default": "ic_memo"},
            "sections": {"type": "array", "default": []},
        },
    },
    {
        "name": "risk_scan",
        "description": "Scan for risk signals across financial, legal, market, and team dimensions.",
        "parameters": {
            "startup_id": {"type": "string", "required": True},
            "categories": {"type": "array", "default": ["financial", "legal", "market", "team"]},
        },
    },
]


class ToolRegistry:
    """In-memory registry of tools available to workflow agents."""

    @staticmethod
    def list_tools() -> list[dict]:
        """Return all available tool definitions."""
        return list(_TOOLS)

    @staticmethod
    def get_tool(tool_name: str) -> dict | None:
        """Return a single tool definition by name, or None if not found."""
        for tool in _TOOLS:
            if tool["name"] == tool_name:
                return dict(tool)
        return None
