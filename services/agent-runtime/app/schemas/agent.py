from uuid import UUID

from pydantic import BaseModel


class AgentDefinitionRead(BaseModel):
    id: UUID
    name: str
    description: str
    capabilities: list[str]
    tools: list[str]
    max_tool_calls: int
    token_budget: int

    model_config = {"from_attributes": True}


class ToolDefinition(BaseModel):
    name: str
    description: str
    parameters: dict
