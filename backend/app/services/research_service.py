import logging
import uuid

from fastapi import HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.models import ResearchJob, ResearchJobStatus, User, UserRole
from app.schemas.research import CreateResearchJobRequest
from app.services.audit_service import record_audit_event
from app.services.rag_service import resolve_scoped_collections
from app.services.research_graph import build_research_graph

logger = logging.getLogger(__name__)


async def create_research_job(
    db: AsyncSession,
    *,
    user: User,
    payload: CreateResearchJobRequest,
    ip_address: str | None = None,
) -> ResearchJob:
    """Create a research job scoped to authorized collections and trigger execution."""
    scoped_ids = await resolve_scoped_collections(
        db,
        user=user,
        requested_ids=payload.collection_ids,
    )
    title = (payload.title or payload.query).strip()[:120]

    job = ResearchJob(
        org_id=user.org_id,
        user_id=user.id,
        title=title,
        query=payload.query.strip(),
        collection_ids=[str(cid) for cid in scoped_ids],
        plan={"include_web_search": payload.include_web_search},
        status=ResearchJobStatus.PENDING.value,
        progress=0,
    )
    db.add(job)
    await db.flush()

    await record_audit_event(
        db,
        org_id=user.org_id,
        actor_user_id=user.id,
        action="research.job.created",
        resource_type="research_job",
        resource_id=str(job.id),
        details={"scoped_collections": len(scoped_ids)},
        ip_address=ip_address,
    )
    await db.commit()
    await db.refresh(job)

    settings = get_settings()
    if settings.ingestion_mode == "celery":
        from app.workers.tasks import run_research_job_task

        run_research_job_task.delay(str(job.id))
    else:
        await run_research_job(db, job_id=job.id)
        await db.refresh(job)

    return job


async def run_research_job(db: AsyncSession, *, job_id: uuid.UUID) -> ResearchJob:
    """Execute the 4-stage LangGraph research pipeline for a persisted ResearchJob."""
    job = (await db.execute(select(ResearchJob).where(ResearchJob.id == job_id))).scalar_one_or_none()
    if job is None:
        raise ValueError(f"ResearchJob {job_id} not found.")

    user = (await db.execute(select(User).where(User.id == job.user_id))).scalar_one_or_none()
    if user is None or not user.is_active:
        job.status = ResearchJobStatus.FAILED.value
        job.error_message = "Job owner is inactive or missing."
        await db.commit()
        await db.refresh(job)
        return job

    requested_uuids = [uuid.UUID(cid) for cid in job.collection_ids] if job.collection_ids else None

    async def _on_stage(
        stage: ResearchJobStatus,
        progress: int,
        plan_patch: dict[str, object] | None,
    ) -> None:
        job.status = stage.value
        job.progress = progress
        if plan_patch is not None:
            job.plan = {**job.plan, **plan_patch}
        await db.commit()

    try:
        compiled = build_research_graph(
            db,
            user=user,
            collection_ids=requested_uuids,
            include_web_search=bool((job.plan or {}).get("include_web_search", False)),
            on_stage=_on_stage,
        )
        final_state = await compiled.ainvoke({"query": job.query})

        job.plan = {
            **job.plan,
            "sub_queries": final_state.get("sub_queries", []),
        }
        job.citations = final_state.get("citations", [])
        job.findings = final_state.get("findings", [])
        job.conflicts = final_state.get("conflicts", [])
        job.report_markdown = str(final_state.get("report_markdown", ""))
        job.status = ResearchJobStatus.COMPLETED.value
        job.progress = 100
        job.error_message = None
        await db.commit()
        await db.refresh(job)
        return job
    except Exception as exc:
        logger.exception("Research job %s failed", job_id)
        job.status = ResearchJobStatus.FAILED.value
        job.error_message = str(exc)[:1000]
        await db.commit()
        await db.refresh(job)
        return job


async def list_research_jobs(db: AsyncSession, *, user: User) -> list[ResearchJob]:
    stmt = select(ResearchJob).where(ResearchJob.org_id == user.org_id)
    if user.role != UserRole.ORG_ADMIN.value:
        stmt = stmt.where(ResearchJob.user_id == user.id)
    stmt = stmt.order_by(desc(ResearchJob.created_at))
    return list((await db.execute(stmt)).scalars().all())


async def get_research_job(
    db: AsyncSession,
    *,
    user: User,
    job_id: uuid.UUID,
) -> ResearchJob:
    stmt = select(ResearchJob).where(ResearchJob.id == job_id, ResearchJob.org_id == user.org_id)
    if user.role != UserRole.ORG_ADMIN.value:
        stmt = stmt.where(ResearchJob.user_id == user.id)
    job = (await db.execute(stmt)).scalar_one_or_none()
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Research job not found.")
    return job


async def delete_research_job(
    db: AsyncSession,
    *,
    user: User,
    job_id: uuid.UUID,
) -> None:
    job = await get_research_job(db, user=user, job_id=job_id)
    await db.delete(job)
    await db.commit()
