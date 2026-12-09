import uuid

from fastapi import HTTPException, status
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.models import (
    Agent,
    AgentRun,
    AuditLog,
    Collection,
    CollectionVisibility,
    Conversation,
    Document,
    DocumentChunk,
    DocumentStatus,
    Message,
    Organization,
    ResearchJob,
    ResearchJobStatus,
    User,
)
from app.schemas.org import (
    CreateMemberRequest,
    OrgAnalyticsOut,
    OrgIntegrationsOut,
    UpdateMemberRequest,
    UpdateOrgIntegrationsRequest,
)
from app.services.audit_service import record_audit_event


async def get_organization(db: AsyncSession, org_id: uuid.UUID) -> Organization:
    org = (await db.execute(select(Organization).where(Organization.id == org_id))).scalar_one_or_none()
    if org is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found.")
    return org


async def list_members(db: AsyncSession, org_id: uuid.UUID) -> list[User]:
    stmt = select(User).where(User.org_id == org_id).order_by(User.created_at.asc())
    return list((await db.execute(stmt)).scalars().all())


async def create_member(
    db: AsyncSession,
    *,
    org_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    payload: CreateMemberRequest,
    ip_address: str | None = None,
) -> User:
    email_normalized = payload.email.strip().lower()
    existing = (
        await db.execute(select(User).where(User.org_id == org_id, User.email == email_normalized))
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A member with this email already exists in the organization.",
        )

    member = User(
        org_id=org_id,
        email=email_normalized,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        role=payload.role.value,
        is_active=True,
    )
    db.add(member)
    await db.flush()

    await record_audit_event(
        db,
        org_id=org_id,
        actor_user_id=actor_user_id,
        action="member.created",
        resource_type="user",
        resource_id=str(member.id),
        details={"email": member.email, "role": member.role},
        ip_address=ip_address,
    )
    await db.commit()
    await db.refresh(member)
    return member


async def update_member(
    db: AsyncSession,
    *,
    org_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    member_id: uuid.UUID,
    payload: UpdateMemberRequest,
    ip_address: str | None = None,
) -> User:
    member = (
        await db.execute(select(User).where(User.id == member_id, User.org_id == org_id))
    ).scalar_one_or_none()
    if member is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found.")

    changes: dict[str, object] = {}
    if payload.full_name is not None:
        member.full_name = payload.full_name.strip()
        changes["full_name"] = member.full_name
    if payload.role is not None:
        member.role = payload.role.value
        changes["role"] = member.role
    if payload.is_active is not None:
        if member.id == actor_user_id and not payload.is_active:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="You cannot deactivate your own account.",
            )
        member.is_active = payload.is_active
        changes["is_active"] = member.is_active

    await record_audit_event(
        db,
        org_id=org_id,
        actor_user_id=actor_user_id,
        action="member.updated",
        resource_type="user",
        resource_id=str(member.id),
        details=changes,
        ip_address=ip_address,
    )
    await db.commit()
    await db.refresh(member)
    return member


async def list_audit_logs(
    db: AsyncSession,
    *,
    org_id: uuid.UUID,
    limit: int = 50,
    action: str | None = None,
    resource_type: str | None = None,
) -> list[AuditLog]:
    stmt = select(AuditLog).where(AuditLog.org_id == org_id)
    if action:
        stmt = stmt.where(AuditLog.action.ilike(f"%{action.strip()}%"))
    if resource_type:
        stmt = stmt.where(AuditLog.resource_type == resource_type.strip())
    stmt = stmt.order_by(desc(AuditLog.created_at)).limit(min(limit, 200))
    return list((await db.execute(stmt)).scalars().all())


async def _count(db: AsyncSession, stmt) -> int:  # type: ignore[no-untyped-def]
    return int((await db.execute(stmt)).scalar_one() or 0)


async def get_org_analytics(db: AsyncSession, *, org_id: uuid.UUID) -> OrgAnalyticsOut:
    """Compute organization-scoped usage and ingestion analytics."""
    return OrgAnalyticsOut(
        total_members=await _count(db, select(func.count(User.id)).where(User.org_id == org_id)),
        active_members=await _count(
            db,
            select(func.count(User.id)).where(User.org_id == org_id, User.is_active.is_(True)),
        ),
        total_collections=await _count(
            db, select(func.count(Collection.id)).where(Collection.org_id == org_id)
        ),
        restricted_collections=await _count(
            db,
            select(func.count(Collection.id)).where(
                Collection.org_id == org_id,
                Collection.visibility == CollectionVisibility.RESTRICTED.value,
            ),
        ),
        total_documents=await _count(
            db, select(func.count(Document.id)).where(Document.org_id == org_id)
        ),
        indexed_documents=await _count(
            db,
            select(func.count(Document.id)).where(
                Document.org_id == org_id,
                Document.status == DocumentStatus.INDEXED.value,
            ),
        ),
        failed_documents=await _count(
            db,
            select(func.count(Document.id)).where(
                Document.org_id == org_id,
                Document.status == DocumentStatus.FAILED.value,
            ),
        ),
        total_chunks=await _count(
            db, select(func.count(DocumentChunk.id)).where(DocumentChunk.org_id == org_id)
        ),
        total_conversations=await _count(
            db, select(func.count(Conversation.id)).where(Conversation.org_id == org_id)
        ),
        total_messages=await _count(
            db, select(func.count(Message.id)).where(Message.org_id == org_id)
        ),
        total_research_jobs=await _count(
            db, select(func.count(ResearchJob.id)).where(ResearchJob.org_id == org_id)
        ),
        completed_research_jobs=await _count(
            db,
            select(func.count(ResearchJob.id)).where(
                ResearchJob.org_id == org_id,
                ResearchJob.status == ResearchJobStatus.COMPLETED.value,
            ),
        ),
        total_agents=await _count(db, select(func.count(Agent.id)).where(Agent.org_id == org_id)),
        total_agent_runs=await _count(
            db, select(func.count(AgentRun.id)).where(AgentRun.org_id == org_id)
        ),
        audit_events_count=await _count(
            db, select(func.count(AuditLog.id)).where(AuditLog.org_id == org_id)
        ),
    )


def _format_integrations(org: Organization) -> OrgIntegrationsOut:
    settings = get_settings()
    org_cfg = org.settings or {}
    has_gemini = bool(settings.gemini_api_key.strip())
    has_openai = bool(settings.openai_api_key.strip())
    if settings.llm_provider == "gemini" or (settings.llm_provider == "auto" and has_gemini):
        active_llm_provider = "gemini"
        active_llm_model = settings.gemini_chat_model
    elif settings.llm_provider == "openai" or (settings.llm_provider == "auto" and has_openai):
        active_llm_provider = "openai"
        active_llm_model = settings.openai_chat_model
    else:
        active_llm_provider = "fallback"
        active_llm_model = "grounded-fallback"

    if settings.embedding_provider == "gemini" or (
        settings.embedding_provider == "auto" and has_gemini
    ):
        active_emb_provider = "gemini"
        active_emb_model = settings.gemini_embedding_model
    elif settings.embedding_provider == "openai" or (
        settings.embedding_provider == "auto" and has_openai
    ):
        active_emb_provider = "openai"
        active_emb_model = settings.openai_embedding_model
    else:
        active_emb_provider = "deterministic"
        active_emb_model = "hash-1536"

    return OrgIntegrationsOut(
        llm_provider=active_llm_provider,
        llm_model=active_llm_model,
        llm_api_key_configured=has_gemini or has_openai,
        embedding_provider=active_emb_provider,
        embedding_model=active_emb_model,
        reranker_provider=settings.reranker_provider,
        storage_provider=settings.storage_provider,
        ingestion_mode=settings.ingestion_mode,
        default_top_k=int(str(org_cfg.get("default_top_k", 5))),
        strict_citation_mode=bool(org_cfg.get("strict_citation_mode", True)),
        retention_days=int(str(org_cfg.get("retention_days", 365))),
    )


async def get_org_integrations(db: AsyncSession, *, org_id: uuid.UUID) -> OrgIntegrationsOut:
    org = await get_organization(db, org_id)
    return _format_integrations(org)


async def update_org_integrations(
    db: AsyncSession,
    *,
    org_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    payload: UpdateOrgIntegrationsRequest,
    ip_address: str | None = None,
) -> OrgIntegrationsOut:
    org = await get_organization(db, org_id)
    new_settings = dict(org.settings or {})
    if payload.default_top_k is not None:
        new_settings["default_top_k"] = payload.default_top_k
    if payload.strict_citation_mode is not None:
        new_settings["strict_citation_mode"] = payload.strict_citation_mode
    if payload.retention_days is not None:
        new_settings["retention_days"] = payload.retention_days
    org.settings = new_settings

    await record_audit_event(
        db,
        org_id=org_id,
        actor_user_id=actor_user_id,
        action="org.integrations.updated",
        resource_type="organization",
        resource_id=str(org_id),
        details=new_settings,
        ip_address=ip_address,
    )
    await db.commit()
    await db.refresh(org)
    return _format_integrations(org)
