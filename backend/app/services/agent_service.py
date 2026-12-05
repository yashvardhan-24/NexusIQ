import logging
import time
import uuid

from fastapi import HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Agent, AgentRun, AgentRunStatus, AgentStatus, User
from app.schemas.agent import CreateAgentRequest, UpdateAgentRequest
from app.services.agent_runtime import build_agent_graph
from app.services.audit_service import record_audit_event

logger = logging.getLogger(__name__)


async def list_agents(db: AsyncSession, *, org_id: uuid.UUID) -> list[Agent]:
    stmt = select(Agent).where(Agent.org_id == org_id).order_by(desc(Agent.created_at))
    return list((await db.execute(stmt)).scalars().all())


async def get_agent(db: AsyncSession, *, org_id: uuid.UUID, agent_id: uuid.UUID) -> Agent:
    agent = (
        await db.execute(select(Agent).where(Agent.id == agent_id, Agent.org_id == org_id))
    ).scalar_one_or_none()
    if agent is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent not found.")
    return agent


async def create_agent(
    db: AsyncSession,
    *,
    user: User,
    payload: CreateAgentRequest,
    ip_address: str | None = None,
) -> Agent:
    name_clean = payload.name.strip()
    existing = (
        await db.execute(select(Agent).where(Agent.org_id == user.org_id, Agent.name == name_clean))
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An agent with this name already exists.",
        )

    agent = Agent(
        org_id=user.org_id,
        created_by=user.id,
        name=name_clean,
        role=payload.role.strip(),
        description=payload.description.strip(),
        system_prompt=payload.system_prompt.strip(),
        status=payload.status.value,
        allowed_tools=payload.allowed_tools,
        allowed_collection_ids=[str(cid) for cid in payload.allowed_collection_ids],
    )
    db.add(agent)
    await db.flush()

    await record_audit_event(
        db,
        org_id=user.org_id,
        actor_user_id=user.id,
        action="agent.created",
        resource_type="agent",
        resource_id=str(agent.id),
        details={"name": agent.name, "tools": agent.allowed_tools},
        ip_address=ip_address,
    )
    await db.commit()
    await db.refresh(agent)
    return agent


async def update_agent(
    db: AsyncSession,
    *,
    user: User,
    agent_id: uuid.UUID,
    payload: UpdateAgentRequest,
    ip_address: str | None = None,
) -> Agent:
    agent = await get_agent(db, org_id=user.org_id, agent_id=agent_id)
    if payload.name is not None:
        agent.name = payload.name.strip()
    if payload.role is not None:
        agent.role = payload.role.strip()
    if payload.description is not None:
        agent.description = payload.description.strip()
    if payload.system_prompt is not None:
        agent.system_prompt = payload.system_prompt.strip()
    if payload.status is not None:
        agent.status = payload.status.value
    if payload.allowed_tools is not None:
        agent.allowed_tools = payload.allowed_tools
    if payload.allowed_collection_ids is not None:
        agent.allowed_collection_ids = [str(cid) for cid in payload.allowed_collection_ids]

    await record_audit_event(
        db,
        org_id=user.org_id,
        actor_user_id=user.id,
        action="agent.updated",
        resource_type="agent",
        resource_id=str(agent.id),
        ip_address=ip_address,
    )
    await db.commit()
    await db.refresh(agent)
    return agent


async def delete_agent(
    db: AsyncSession,
    *,
    user: User,
    agent_id: uuid.UUID,
    ip_address: str | None = None,
) -> None:
    agent = await get_agent(db, org_id=user.org_id, agent_id=agent_id)
    await db.delete(agent)
    await record_audit_event(
        db,
        org_id=user.org_id,
        actor_user_id=user.id,
        action="agent.deleted",
        resource_type="agent",
        resource_id=str(agent_id),
        ip_address=ip_address,
    )
    await db.commit()


async def run_agent(
    db: AsyncSession,
    *,
    user: User,
    agent_id: uuid.UUID,
    input_text: str,
    ip_address: str | None = None,
) -> AgentRun:
    agent = await get_agent(db, org_id=user.org_id, agent_id=agent_id)
    if agent.status == AgentStatus.ARCHIVED.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Archived agents cannot be executed.",
        )

    run = AgentRun(
        org_id=user.org_id,
        agent_id=agent.id,
        triggered_by=user.id,
        input_text=input_text.strip(),
        status=AgentRunStatus.RUNNING.value,
    )
    db.add(run)
    await db.flush()

    t0 = time.perf_counter()
    try:
        compiled = build_agent_graph(db, agent=agent, user=user)
        final_state = await compiled.ainvoke({"input_text": run.input_text})
        run.output_text = str(final_state.get("output_text", ""))
        run.trace_steps = final_state.get("trace_steps", [])
        run.citations = final_state.get("citations", [])
        run.duration_ms = max(1, int((time.perf_counter() - t0) * 1000))
        run.status = AgentRunStatus.COMPLETED.value
    except Exception as exc:
        logger.exception("Agent run %s failed", run.id)
        run.status = AgentRunStatus.FAILED.value
        run.error_message = str(exc)[:1000]
        run.duration_ms = max(1, int((time.perf_counter() - t0) * 1000))

    await record_audit_event(
        db,
        org_id=user.org_id,
        actor_user_id=user.id,
        action="agent.executed",
        resource_type="agent",
        resource_id=str(agent.id),
        details={"run_id": str(run.id), "status": run.status, "duration_ms": run.duration_ms},
        ip_address=ip_address,
    )
    await db.commit()
    await db.refresh(run)
    return run


async def list_agent_runs(
    db: AsyncSession,
    *,
    org_id: uuid.UUID,
    agent_id: uuid.UUID,
) -> list[AgentRun]:
    await get_agent(db, org_id=org_id, agent_id=agent_id)
    stmt = (
        select(AgentRun)
        .where(AgentRun.org_id == org_id, AgentRun.agent_id == agent_id)
        .order_by(desc(AgentRun.created_at))
        .limit(50)
    )
    return list((await db.execute(stmt)).scalars().all())
