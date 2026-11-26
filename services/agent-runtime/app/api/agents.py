from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from shared.auth.middleware import CurrentUser, get_current_user
from shared.db.session import get_tenant_db

from app.core.agent_registry import AgentRegistry
from app.core.tool_registry import ToolRegistry
from app.schemas.agent import AgentDefinitionRead

router = APIRouter()
agent_registry = AgentRegistry()
tool_registry = ToolRegistry()


@router.get("/v1/agents", response_model=list[AgentDefinitionRead])
async def list_agents(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
):
    """List all registered agent definitions for the current tenant."""
    agents = await agent_registry.list_agents(db, user.tenant_id)
    return agents


@router.get("/v1/agents/{agent_name}", response_model=AgentDefinitionRead)
async def get_agent(
    agent_name: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_tenant_db)],
):
    """Get a specific agent definition by name."""
    agent = await agent_registry.get_agent(agent_name, db, user.tenant_id)
    if agent is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Agent '{agent_name}' not found")
    return agent


@router.get("/v1/tools")
async def list_tools(
    user: Annotated[CurrentUser, Depends(get_current_user)],
):
    """List all available tools that agents can use."""
    return tool_registry.list_tools()
