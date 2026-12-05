import asyncio
import uuid

from app.db.session import get_session_factory
from app.services.ingestion_service import run_ingestion_pipeline
from app.services.research_service import run_research_job
from app.workers.celery_app import celery_app


async def _process_async(document_id: uuid.UUID) -> str:
    factory = get_session_factory()
    async with factory() as session:
        doc = await run_ingestion_pipeline(session, document_id=document_id)
        return doc.status


async def _research_async(job_id: uuid.UUID) -> str:
    factory = get_session_factory()
    async with factory() as session:
        job = await run_research_job(session, job_id=job_id)
        return job.status


@celery_app.task(name="ekp.process_document", bind=True, max_retries=3)
def process_document_task(self, document_id: str) -> str:  # type: ignore[no-untyped-def]
    """Celery task to parse, chunk, and embed an uploaded document."""
    try:
        return asyncio.run(_process_async(uuid.UUID(document_id)))
    except Exception as exc:
        raise self.retry(exc=exc, countdown=10) from exc


@celery_app.task(name="ekp.run_research_job", bind=True, max_retries=2)
def run_research_job_task(self, job_id: str) -> str:  # type: ignore[no-untyped-def]
    """Celery task to execute a multi-step LangGraph Research AI job."""
    try:
        return asyncio.run(_research_async(uuid.UUID(job_id)))
    except Exception as exc:
        raise self.retry(exc=exc, countdown=15) from exc
