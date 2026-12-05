import uuid

from fastapi import APIRouter, Request, Response, status

from app.api.deps import CurrentUser, DbSession, ResearchAnalystUser
from app.schemas.agent import (
    AgentOut,
    AgentRunOut,
    CreateAgentRequest,
    RunAgentRequest,
    ToolDescriptorOut,
    UpdateAgentRequest,
)
from app.services import agent_service
from app.services.agent_runtime import AGENT_TOOLS

router = APIRouter(prefix="/agents", tags=["agent-studio"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.get("/tools", response_model=list[ToolDescriptorOut])
async def list_tools(current_user: CurrentUser) -> list[ToolDescriptorOut]:
    """Return available sandboxed tools in Agent Studio."""
    return [ToolDescriptorOut(**meta) for meta in AGENT_TOOLS.values()]


@router.get("", response_model=list[AgentOut])
async def list_agents(
    current_user: CurrentUser,
    db: DbSession,
) -> list[AgentOut]:
    """List agents configured in the caller's organization."""
    agents = await agent_service.list_agents(db, org_id=current_user.org_id)
    return [AgentOut.model_validate(a) for a in agents]


@router.post("", response_model=AgentOut, status_code=status.HTTP_201_CREATED)
async def create_agent(
    payload: CreateAgentRequest,
    request: Request,
    current_user: ResearchAnalystUser,
    db: DbSession,
) -> AgentOut:
    """Create a new enterprise agent in the caller's organization."""
    agent = await agent_service.create_agent(
        db,
        user=current_user,
        payload=payload,
        ip_address=_client_ip(request),
    )
    return AgentOut.model_validate(agent)


@router.patch("/{agent_id}", response_model=AgentOut)
async def update_agent(
    agent_id: uuid.UUID,
    payload: UpdateAgentRequest,
    request: Request,
    current_user: ResearchAnalystUser,
    db: DbSession,
) -> AgentOut:
    """Update an existing agent configuration."""
    agent = await agent_service.update_agent(
        db,
        user=current_user,
        agent_id=agent_id,
        payload=payload,
        ip_address=_client_ip(request),
    )
    return AgentOut.model_validate(agent)


@router.delete("/{agent_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_agent(
    agent_id: uuid.UUID,
    request: Request,
    current_user: ResearchAnalystUser,
    db: DbSession,
) -> Response:
    """Delete an agent and its run history."""
    await agent_service.delete_agent(
        db,
        user=current_user,
        agent_id=agent_id,
        ip_address=_client_ip(request),
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{agent_id}/run", response_model=AgentRunOut, status_code=status.HTTP_201_CREATED)
async def run_agent(
    agent_id: uuid.UUID,
    payload: RunAgentRequest,
    request: Request,
    current_user: ResearchAnalystUser,
    db: DbSession,
) -> AgentRunOut:
    """Execute an agent with user-scoped collection permissions and return its trace."""
    run = await agent_service.run_agent(
        db,
        user=current_user,
        agent_id=agent_id,
        input_text=payload.input_text,
        ip_address=_client_ip(request),
    )
    return AgentRunOut.model_validate(run)


@router.get("/{agent_id}/runs", response_model=list[AgentRunOut])
async def list_agent_runs(
    agent_id: uuid.UUID,
    current_user: CurrentUser,
    db: DbSession,
) -> list[AgentRunOut]:
    """List recent execution runs and traces for an agent."""
    runs = await agent_service.list_agent_runs(
        db,
        org_id=current_user.org_id,
        agent_id=agent_id,
    )
    return [AgentRunOut.model_validate(r) for r in runs]
