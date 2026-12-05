import uuid
from typing import Annotated

from fastapi import APIRouter, File, Form, Query, Request, Response, UploadFile, status

from app.api.deps import CurrentUser, DbSession
from app.schemas.document import DocumentChunkOut, DocumentDetailOut, DocumentOut
from app.services import ingestion_service

router = APIRouter(prefix="/documents", tags=["documents"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.get("", response_model=list[DocumentOut])
async def list_documents(
    current_user: CurrentUser,
    db: DbSession,
    collection_id: Annotated[uuid.UUID | None, Query()] = None,
) -> list[DocumentOut]:
    """List documents visible to the authenticated user."""
    docs = await ingestion_service.list_documents(
        db,
        user=current_user,
        collection_id=collection_id,
    )
    return [DocumentOut.model_validate(doc) for doc in docs]


@router.post("/upload", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def upload_document(
    collection_id: Annotated[uuid.UUID, Form()],
    file: Annotated[UploadFile, File()],
    request: Request,
    current_user: CurrentUser,
    db: DbSession,
    title: Annotated[str | None, Form()] = None,
) -> DocumentOut:
    """Upload a document to a permitted collection and trigger ingestion."""
    raw_bytes = await file.read()
    doc = await ingestion_service.upload_and_ingest_document(
        db,
        user=current_user,
        collection_id=collection_id,
        filename=file.filename or "document.txt",
        mime_type=file.content_type or "application/octet-stream",
        data=raw_bytes,
        title=title,
        ip_address=_client_ip(request),
    )
    return DocumentOut.model_validate(doc)


@router.get("/{document_id}", response_model=DocumentDetailOut)
async def get_document(
    document_id: uuid.UUID,
    current_user: CurrentUser,
    db: DbSession,
) -> DocumentDetailOut:
    """Return document metadata and parsed chunks if permitted."""
    doc, chunks = await ingestion_service.get_document_detail(
        db,
        user=current_user,
        document_id=document_id,
    )
    return DocumentDetailOut(
        document=DocumentOut.model_validate(doc),
        chunks=[DocumentChunkOut.model_validate(chunk) for chunk in chunks],
    )


@router.post("/{document_id}/reingest", response_model=DocumentOut)
async def reingest_document(
    document_id: uuid.UUID,
    current_user: CurrentUser,
    db: DbSession,
) -> DocumentOut:
    """Re-run parsing, chunking, and embedding for an existing document."""
    doc, _ = await ingestion_service.get_document_detail(
        db,
        user=current_user,
        document_id=document_id,
    )
    updated = await ingestion_service.run_ingestion_pipeline(db, document_id=doc.id)
    return DocumentOut.model_validate(updated)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    document_id: uuid.UUID,
    request: Request,
    current_user: CurrentUser,
    db: DbSession,
) -> Response:
    """Delete a document, its chunks, and its stored object."""
    await ingestion_service.delete_document(
        db,
        user=current_user,
        document_id=document_id,
        ip_address=_client_ip(request),
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
