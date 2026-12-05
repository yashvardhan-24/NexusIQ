import asyncio
import uuid

from app.db.session import get_session_factory
from app.services.ingestion_service import run_ingestion_pipeline
from app.workers.celery_app import celery_app


async def _process_async(document_id: uuid.UUID) -> str:
    factory = get_session_factory()
    async with factory() as session:
        doc = await run_ingestion_pipeline(session, document_id=document_id)
        return doc.status


@celery_app.task(name="ekp.process_document", bind=True, max_retries=3)
def process_document_task(self, document_id: str) -> str:  # type: ignore[no-untyped-def]
    """Celery task to parse, chunk, and embed an uploaded document."""
    try:
        return asyncio.run(_process_async(uuid.UUID(document_id)))
    except Exception as exc:
        raise self.retry(exc=exc, countdown=10) from exc
