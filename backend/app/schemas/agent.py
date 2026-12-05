import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.db.models import AgentRunStatus, AgentStatus
from app.schemas.knowledge import CitationOut
from app.services.agent_runtime import AGENT_TOOLS


class ToolDescriptorOut(BaseModel):
    name: str
    description: str


class CreateAgentRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    role: str = Field(default="", max_length=255)
    description: str = Field(default="", max_length=2000)
    system_prompt: str = Field(default="", max_length=4000)
    status: AgentStatus = AgentStatus.ACTIVE
    allowed_tools: list[str] = Field(default_factory=lambda: ["knowledge_search", "citation_verify"])
    allowed_collection_ids: list[uuid.UUID] = Field(default_factory=list)

    @field_validator("allowed_tools")
    @classmethod
    def validate_tools(cls, tools: list[str]) -> list[str]:
        invalid = [t for t in tools if t not in AGENT_TOOLS]
        if invalid:
            raise ValueError(f"Unsupported tool(s): {', '.join(invalid)}")
        return list(dict.fromkeys(tools))


class UpdateAgentRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    role: str | None = Field(default=None, max_length=255)
    description: str | None = Field(default=None, max_length=2000)
    system_prompt: str | None = Field(default=None, max_length=4000)
    status: AgentStatus | None = None
    allowed_tools: list[str] | None = None
    allowed_collection_ids: list[uuid.UUID] | None = None

    @field_validator("allowed_tools")
    @classmethod
    def validate_tools(cls, tools: list[str] | None) -> list[str] | None:
        if tools is None:
            return None
        invalid = [t for t in tools if t not in AGENT_TOOLS]
        if invalid:
            raise ValueError(f"Unsupported tool(s): {', '.join(invalid)}")
        return list(dict.fromkeys(tools))


class AgentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    org_id: uuid.UUID
    created_by: uuid.UUID | None
    name: str
    role: str
    description: str
    system_prompt: str
    status: AgentStatus
    allowed_tools: list[str]
    allowed_collection_ids: list[str]
    created_at: datetime
    updated_at: datetime


class RunAgentRequest(BaseModel):
    input_text: str = Field(min_length=1, max_length=4000)


class TraceStepOut(BaseModel):
    step: str
    tool: str
    detail: str
    duration_ms: int


class AgentRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    org_id: uuid.UUID
    agent_id: uuid.UUID
    triggered_by: uuid.UUID | None
    input_text: str
    output_text: str
    status: AgentRunStatus
    trace_steps: list[TraceStepOut]
    citations: list[CitationOut]
    duration_ms: int
    error_message: str | None
    created_at: datetime
