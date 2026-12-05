import hashlib
import logging
import uuid
from pathlib import Path

from fastapi import HTTPException, status
from sqlalchemy import delete, desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.models import (
    AccessLevel,
    Collection,
    CollectionPermission,
    Document,
    DocumentChunk,
    DocumentStatus,
    User,
    UserRole,
)
from app.providers.base import EmbeddingProvider, StorageProvider
from app.providers.embeddings import get_embedding_provider
from app.providers.storage import get_storage_provider
from app.services.audit_service import record_audit_event
from app.services.collection_service import get_permitted_collection_ids
from app.services.parsing import chunk_sections, is_supported_filename, parse_document_bytes

logger = logging.getLogger(__name__)


async def _ensure_collection_write_access(
    db: AsyncSession,
    *,
    user: User,
    collection_id: uuid.UUID,
) -> Collection:
    collection = (
        await db.execute(
            select(Collection).where(Collection.id == collection_id, Collection.org_id == user.org_id)
        )
    ).scalar_one_or_none()
    if collection is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Collection not found.")

    if user.role in {UserRole.ORG_ADMIN.value, UserRole.KNOWLEDGE_MANAGER.value}:
        return collection

    perm = (
        await db.execute(
            select(CollectionPermission).where(
                CollectionPermission.collection_id == collection.id,
                CollectionPermission.access_level.in_(
                    [AccessLevel.WRITE.value, AccessLevel.ADMIN.value]
                ),
                (CollectionPermission.user_id == user.id)
                | (CollectionPermission.role == user.role),
            )
        )
    ).scalar_one_or_none()
    if perm is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Write access to this collection is required to upload documents.",
        )
    return collection


async def upload_and_ingest_document(
    db: AsyncSession,
    *,
    user: User,
    collection_id: uuid.UUID,
    filename: str,
    mime_type: str,
    data: bytes,
    title: str | None = None,
    ip_address: str | None = None,
    storage: StorageProvider | None = None,
    embedder: EmbeddingProvider | None = None,
) -> Document:
    """Persist raw file to object storage, create Document record, and run or enqueue ingestion."""
    settings = get_settings()
    clean_name = Path(filename or "document.txt").name
    if not is_supported_filename(clean_name):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file type. Supported formats: PDF, DOCX, MD, TXT, CSV.",
        )
    if not data:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum size limit ({settings.max_upload_bytes} bytes).",
        )

    await _ensure_collection_write_access(db, user=user, collection_id=collection_id)

    doc_id = uuid.uuid4()
    checksum = hashlib.sha256(data).hexdigest()
    storage_key = f"orgs/{user.org_id}/collections/{collection_id}/{doc_id}/{clean_name}"

    storage_backend = storage or get_storage_provider()
    await storage_backend.put_object(storage_key, data, mime_type or "application/octet-stream")

    document = Document(
        id=doc_id,
        org_id=user.org_id,
        collection_id=collection_id,
        title=(title or clean_name).strip()[:255],
        filename=clean_name[:255],
        mime_type=(mime_type or "application/octet-stream")[:120],
        size_bytes=len(data),
        storage_key=storage_key,
        checksum_sha256=checksum,
        status=DocumentStatus.PENDING.value,
        uploaded_by=user.id,
    )
    db.add(document)
    await db.flush()

    await record_audit_event(
        db,
        org_id=user.org_id,
        actor_user_id=user.id,
        action="document.uploaded",
        resource_type="document",
        resource_id=str(document.id),
        details={"filename": document.filename, "collection_id": str(collection_id)},
        ip_address=ip_address,
    )
    await db.commit()
    await db.refresh(document)

    if settings.ingestion_mode == "celery":
        from app.workers.tasks import process_document_task

        process_document_task.delay(str(document.id))
    else:
        await run_ingestion_pipeline(
            db,
            document_id=document.id,
            storage=storage_backend,
            embedder=embedder,
        )
        await db.refresh(document)

    return document


async def run_ingestion_pipeline(
    db: AsyncSession,
    *,
    document_id: uuid.UUID,
    storage: StorageProvider | None = None,
    embedder: EmbeddingProvider | None = None,
) -> Document:
    """Execute parsing -> chunking -> embedding -> indexing for a stored document."""
    doc = (await db.execute(select(Document).where(Document.id == document_id))).scalar_one_or_none()
    if doc is None:
        raise ValueError(f"Document {document_id} not found.")

    storage_backend = storage or get_storage_provider()
    embed_backend = embedder or get_embedding_provider()

    try:
        doc.status = DocumentStatus.PARSING.value
        doc.error_message = None
        await db.commit()

        raw_bytes = await storage_backend.get_object(doc.storage_key)
        sections, page_count = parse_document_bytes(doc.filename, raw_bytes)

        doc.status = DocumentStatus.CHUNKING.value
        doc.page_count = page_count
        await db.commit()

        chunks = chunk_sections(sections)
        if not chunks:
            raise ValueError("Document produced zero indexable chunks.")

        doc.status = DocumentStatus.EMBEDDING.value
        await db.commit()

        vectors = await embed_backend.embed_documents([c.content for c in chunks])

        # Idempotent replacement of chunks for re-ingestion safety
        await db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == doc.id))
        for chunk, vector in zip(chunks, vectors, strict=True):
            db.add(
                DocumentChunk(
                    org_id=doc.org_id,
                    collection_id=doc.collection_id,
                    document_id=doc.id,
                    chunk_index=chunk.chunk_index,
                    page_number=chunk.page_number,
                    section_title=chunk.section_title[:255],
                    content=chunk.content,
                    token_count=chunk.token_count,
                    embedding=vector,
                )
            )

        doc.chunk_count = len(chunks)
        doc.status = DocumentStatus.INDEXED.value
        await db.commit()
        await db.refresh(doc)
        return doc
    except Exception as exc:
        logger.exception("Ingestion failed for document %s", document_id)
        doc.status = DocumentStatus.FAILED.value
        doc.error_message = str(exc)[:1000]
        await db.commit()
        await db.refresh(doc)
        return doc


async def list_documents(
    db: AsyncSession,
    *,
    user: User,
    collection_id: uuid.UUID | None = None,
) -> list[Document]:
    """List documents strictly within the user's org and permitted collections."""
    permitted_ids = await get_permitted_collection_ids(db, user)
    if not permitted_ids:
        return []

    stmt = select(Document).where(
        Document.org_id == user.org_id,
        Document.collection_id.in_(permitted_ids),
    )
    if collection_id is not None:
        if collection_id not in permitted_ids:
            return []
        stmt = stmt.where(Document.collection_id == collection_id)

    stmt = stmt.order_by(desc(Document.created_at))
    return list((await db.execute(stmt)).scalars().all())


async def get_document_detail(
    db: AsyncSession,
    *,
    user: User,
    document_id: uuid.UUID,
) -> tuple[Document, list[DocumentChunk]]:
    """Return a document and its chunks only if user has collection permission."""
    permitted_ids = await get_permitted_collection_ids(db, user)
    doc = (
        await db.execute(
            select(Document).where(
                Document.id == document_id,
                Document.org_id == user.org_id,
                Document.collection_id.in_(permitted_ids),
            )
        )
    ).scalar_one_or_none()
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    chunks = list(
        (
            await db.execute(
                select(DocumentChunk)
                .where(DocumentChunk.document_id == doc.id)
                .order_by(DocumentChunk.chunk_index.asc())
            )
        )
        .scalars()
        .all()
    )
    return doc, chunks


async def delete_document(
    db: AsyncSession,
    *,
    user: User,
    document_id: uuid.UUID,
    ip_address: str | None = None,
    storage: StorageProvider | None = None,
) -> None:
    """Delete a document, its chunks, and its stored raw object."""
    doc = (
        await db.execute(
            select(Document).where(Document.id == document_id, Document.org_id == user.org_id)
        )
    ).scalar_one_or_none()
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    await _ensure_collection_write_access(db, user=user, collection_id=doc.collection_id)

    storage_backend = storage or get_storage_provider()
    await storage_backend.delete_object(doc.storage_key)

    await db.delete(doc)
    await record_audit_event(
        db,
        org_id=user.org_id,
        actor_user_id=user.id,
        action="document.deleted",
        resource_type="document",
        resource_id=str(document_id),
        details={"filename": doc.filename},
        ip_address=ip_address,
    )
    await db.commit()
