from sqlalchemy import Column, Integer, String, Text

from shared.models.base import TenantAwareBase

from sqlalchemy.dialects.postgresql import JSON


class AgentDefinition(TenantAwareBase):
    __tablename__ = "agent_definitions"

    name = Column(
        String(100),
        nullable=False,
        index=True,
        comment="intake_agent | research_agent | financial_agent | risk_agent | memo_writer_agent",
    )
    description = Column(Text, nullable=False, default="")
    capabilities = Column(JSON, nullable=False, default=list, comment="JSON list of capability names")
    tools = Column(JSON, nullable=False, default=list, comment="JSON list of tool names")
    max_tool_calls = Column(Integer, nullable=False, default=50)
    token_budget = Column(Integer, nullable=False, default=100000)
