import uuid

from fastapi import APIRouter, Request, Response, status
from fastapi.responses import PlainTextResponse

from app.api.deps import CurrentUser, DbSession, ResearchAnalystUser
from app.schemas.research import CreateResearchJobRequest, ResearchJobOut
from app.services import research_service

router = APIRouter(prefix="/research", tags=["research-ai"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.post("/jobs", response_model=ResearchJobOut, status_code=status.HTTP_201_CREATED)
async def create_job(
    payload: CreateResearchJobRequest,
    request: Request,
    current_user: ResearchAnalystUser,
    db: DbSession,
) -> ResearchJobOut:
    """Launch a multi-step LangGraph research investigation."""
    job = await research_service.create_research_job(
        db,
        user=current_user,
        payload=payload,
        ip_address=_client_ip(request),
    )
    return ResearchJobOut.model_validate(job)


@router.get("/jobs", response_model=list[ResearchJobOut])
async def list_jobs(
    current_user: CurrentUser,
    db: DbSession,
) -> list[ResearchJobOut]:
    """List research jobs accessible to the caller."""
    jobs = await research_service.list_research_jobs(db, user=current_user)
    return [ResearchJobOut.model_validate(job) for job in jobs]


@router.get("/jobs/{job_id}", response_model=ResearchJobOut)
async def get_job(
    job_id: uuid.UUID,
    current_user: CurrentUser,
    db: DbSession,
) -> ResearchJobOut:
    """Fetch full research job status, findings, conflicts, and report."""
    job = await research_service.get_research_job(db, user=current_user, job_id=job_id)
    return ResearchJobOut.model_validate(job)


@router.get("/jobs/{job_id}/export")
async def export_job_markdown(
    job_id: uuid.UUID,
    current_user: CurrentUser,
    db: DbSession,
) -> PlainTextResponse:
    """Export the research report as downloadable Markdown."""
    job = await research_service.get_research_job(db, user=current_user, job_id=job_id)
    return PlainTextResponse(
        content=job.report_markdown,
        media_type="text/markdown",
        headers={"Content-Disposition": f'attachment; filename="research-{job.id}.md"'},
    )


@router.delete("/jobs/{job_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_job(
    job_id: uuid.UUID,
    current_user: ResearchAnalystUser,
    db: DbSession,
) -> Response:
    """Delete a research job."""
    await research_service.delete_research_job(db, user=current_user, job_id=job_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
