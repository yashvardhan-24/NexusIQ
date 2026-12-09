import math
import re
import uuid
from collections.abc import AsyncIterator

from fastapi import HTTPException, status
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    Collection,
    Conversation,
    Document,
    DocumentChunk,
    DocumentStatus,
    Message,
    Organization,
    User,
)
from app.providers.base import EmbeddingProvider, LLMProvider, RankedCandidate, RerankerProvider
from app.providers.embeddings import get_embedding_provider
from app.providers.llm import GeminiLLMProvider, OpenAILLMProvider, get_llm_provider
from app.providers.reranker import get_reranker_provider
from app.schemas.knowledge import CitationOut
from app.services.audit_service import record_audit_event
from app.services.collection_service import get_permitted_collection_ids

_WORD_RE = re.compile(r"[a-z0-9]+")

SYSTEM_PROMPT = (
    "You are NexusIQ, an enterprise knowledge assistant. Answer the user's question strictly "
    "using the provided authorized source excerpts. Cite factual claims inline using bracketed "
    "source numbers like [1] or [2]. If the sources do not contain the answer, clearly state that "
    "the authorized documents do not cover the question."
)


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def _keyword_score(query_tokens: set[str], content: str) -> float:
    if not query_tokens:
        return 0.0
    doc_tokens = set(_WORD_RE.findall(content.lower()))
    if not doc_tokens:
        return 0.0
    return len(query_tokens & doc_tokens) / len(query_tokens)


def _build_citations(ranked: list[RankedCandidate]) -> list[CitationOut]:
    citations: list[CitationOut] = []
    for idx, item in enumerate(ranked, start=1):
        meta = item.metadata
        citations.append(
            CitationOut(
                index=idx,
                chunk_id=item.chunk_id,
                document_id=str(meta["document_id"]),
                document_title=str(meta["document_title"]),
                collection_id=str(meta["collection_id"]),
                collection_name=str(meta["collection_name"]),
                page_number=int(str(meta["page_number"])),
                section_title=str(meta["section_title"]),
                score=round(float(item.score), 4),
                excerpt=item.content,
            )
        )
    return citations


def _format_rag_prompt(
    query: str,
    citations: list[CitationOut],
    history: list[Message],
) -> str:
    parts: list[str] = []
    if history:
        parts.append("Conversation History:")
        for msg in history[-6:]:
            parts.append(f"{msg.role.upper()}: {msg.content}")
        parts.append("")

    if citations:
        parts.append("Authorized Source Excerpts:")
        for cit in citations:
            parts.append(
                f"[{cit.index}] {cit.document_title} | Collection: {cit.collection_name} | "
                f"Page {cit.page_number} | Section: {cit.section_title}\n{cit.excerpt}"
            )
        parts.append("")
    else:
        parts.append("Authorized Source Excerpts:\n(No matching excerpts found.)\n")

    parts.append(f"Question: {query}")
    return "\n".join(parts)


async def resolve_scoped_collections(
    db: AsyncSession,
    *,
    user: User,
    requested_ids: list[uuid.UUID] | None,
) -> list[uuid.UUID]:
    """Intersect user-requested collections with database-verified permitted collections."""
    permitted = await get_permitted_collection_ids(db, user)
    if not permitted:
        return []
    if not requested_ids:
        return permitted
    requested_set = set(requested_ids)
    return [cid for cid in permitted if cid in requested_set]


async def _resolve_org_rag_prefs(
    db: AsyncSession,
    org_id: uuid.UUID,
    requested_top_k: int | None,
) -> tuple[int, bool]:
    org = (
        await db.execute(select(Organization).where(Organization.id == org_id))
    ).scalar_one_or_none()
    cfg = (org.settings if org else None) or {}
    default_top_k = max(1, min(20, int(str(cfg.get("default_top_k", 5)))))
    strict_mode = bool(cfg.get("strict_citation_mode", True))
    return (requested_top_k if requested_top_k is not None else default_top_k), strict_mode


def _active_model_name(llm_backend: LLMProvider) -> str:
    if isinstance(llm_backend, GeminiLLMProvider):
        return llm_backend.model
    if isinstance(llm_backend, OpenAILLMProvider):
        return llm_backend.model
    return "grounded-fallback"


async def retrieve_and_rerank(
    db: AsyncSession,
    *,
    user: User,
    query: str,
    collection_ids: list[uuid.UUID] | None = None,
    top_k: int | None = None,
    embedder: EmbeddingProvider | None = None,
    reranker: RerankerProvider | None = None,
) -> tuple[list[uuid.UUID], list[CitationOut]]:
    """Run permission-filtered hybrid search (vector + keyword RRF) and rerank top results."""
    effective_top_k, _ = await _resolve_org_rag_prefs(db, user.org_id, top_k)
    scoped_ids = await resolve_scoped_collections(
        db,
        user=user,
        requested_ids=collection_ids,
    )
    if not scoped_ids:
        return [], []

    embed_backend = embedder or get_embedding_provider()
    rerank_backend = reranker or get_reranker_provider()
    query_vec = await embed_backend.embed_query(query)

    dialect_name = db.bind.dialect.name if db.bind is not None else "sqlite"
    candidates: list[RankedCandidate]

    if dialect_name == "postgresql":
        candidates = await _hybrid_postgres(
            db,
            org_id=user.org_id,
            scoped_ids=scoped_ids,
            query=query,
            query_vec=query_vec,
            limit=max(20, effective_top_k * 4),
        )
    else:
        candidates = await _hybrid_in_memory(
            db,
            org_id=user.org_id,
            scoped_ids=scoped_ids,
            query=query,
            query_vec=query_vec,
            limit=max(20, effective_top_k * 4),
        )

    reranked = await rerank_backend.rerank(query, candidates, top_k=effective_top_k)
    return scoped_ids, _build_citations(reranked)


async def _hybrid_postgres(
    db: AsyncSession,
    *,
    org_id: uuid.UUID,
    scoped_ids: list[uuid.UUID],
    query: str,
    query_vec: list[float],
    limit: int,
) -> list[RankedCandidate]:
    base_filter = (
        DocumentChunk.org_id == org_id,
        DocumentChunk.collection_id.in_(scoped_ids),
        Document.status == DocumentStatus.INDEXED.value,
    )

    dense_stmt = (
        select(
            DocumentChunk,
            Document.title.label("doc_title"),
            Collection.name.label("col_name"),
            DocumentChunk.embedding.cosine_distance(query_vec).label("distance"),
        )
        .join(Document, Document.id == DocumentChunk.document_id)
        .join(Collection, Collection.id == DocumentChunk.collection_id)
        .where(*base_filter, DocumentChunk.embedding.is_not(None))
        .order_by("distance")
        .limit(limit)
    )
    dense_rows = (await db.execute(dense_stmt)).all()

    ts_vector = func.to_tsvector("english", DocumentChunk.content)
    ts_query = func.plainto_tsquery("english", query)
    fts_rank = func.ts_rank_cd(ts_vector, ts_query)
    fts_stmt = (
        select(
            DocumentChunk,
            Document.title.label("doc_title"),
            Collection.name.label("col_name"),
            fts_rank.label("fts_score"),
        )
        .join(Document, Document.id == DocumentChunk.document_id)
        .join(Collection, Collection.id == DocumentChunk.collection_id)
        .where(*base_filter, ts_vector.op("@@")(ts_query))
        .order_by(desc("fts_score"))
        .limit(limit)
    )
    fts_rows = (await db.execute(fts_stmt)).all()

    return _fuse_rrf(dense_rows, fts_rows)


async def _hybrid_in_memory(
    db: AsyncSession,
    *,
    org_id: uuid.UUID,
    scoped_ids: list[uuid.UUID],
    query: str,
    query_vec: list[float],
    limit: int,
) -> list[RankedCandidate]:
    stmt = (
        select(
            DocumentChunk,
            Document.title.label("doc_title"),
            Collection.name.label("col_name"),
        )
        .join(Document, Document.id == DocumentChunk.document_id)
        .join(Collection, Collection.id == DocumentChunk.collection_id)
        .where(
            DocumentChunk.org_id == org_id,
            DocumentChunk.collection_id.in_(scoped_ids),
            Document.status == DocumentStatus.INDEXED.value,
        )
    )
    rows = (await db.execute(stmt)).all()
    if not rows:
        return []

    query_tokens = set(_WORD_RE.findall(query.lower()))
    dense_scored = sorted(
        rows,
        key=lambda r: _cosine_similarity(query_vec, r[0].embedding or []),
        reverse=True,
    )[:limit]
    keyword_scored = sorted(
        rows,
        key=lambda r: _keyword_score(query_tokens, r[0].content),
        reverse=True,
    )[:limit]

    return _fuse_rrf(dense_scored, keyword_scored)


def _fuse_rrf(dense_rows: list, fts_rows: list) -> list[RankedCandidate]:  # type: ignore[type-arg]
    k = 60.0
    scores: dict[str, float] = {}
    records: dict[str, tuple[DocumentChunk, str, str]] = {}

    for rank, row in enumerate(dense_rows, start=1):
        chunk: DocumentChunk = row[0]
        cid = str(chunk.id)
        scores[cid] = scores.get(cid, 0.0) + 1.0 / (k + rank)
        records[cid] = (chunk, str(row[1]), str(row[2]))

    for rank, row in enumerate(fts_rows, start=1):
        chunk = row[0]
        cid = str(chunk.id)
        scores[cid] = scores.get(cid, 0.0) + 1.0 / (k + rank)
        records[cid] = (chunk, str(row[1]), str(row[2]))

    max_rrf = max(scores.values(), default=1.0) or 1.0
    candidates: list[RankedCandidate] = []
    for cid, raw_score in scores.items():
        chunk, doc_title, col_name = records[cid]
        candidates.append(
            RankedCandidate(
                chunk_id=cid,
                content=chunk.content,
                score=round(raw_score / max_rrf, 4),
                metadata={
                    "document_id": str(chunk.document_id),
                    "document_title": doc_title,
                    "collection_id": str(chunk.collection_id),
                    "collection_name": col_name,
                    "page_number": chunk.page_number,
                    "section_title": chunk.section_title,
                },
            )
        )
    candidates.sort(key=lambda item: item.score, reverse=True)
    return candidates


async def _get_or_create_conversation(
    db: AsyncSession,
    *,
    user: User,
    conversation_id: uuid.UUID | None,
    query: str,
    scoped_ids: list[uuid.UUID],
) -> tuple[Conversation, list[Message]]:
    if conversation_id is not None:
        conv = (
            await db.execute(
                select(Conversation).where(
                    Conversation.id == conversation_id,
                    Conversation.org_id == user.org_id,
                    Conversation.user_id == user.id,
                )
            )
        ).scalar_one_or_none()
        if conv is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Conversation not found.",
            )
        history = list(
            (
                await db.execute(
                    select(Message)
                    .where(Message.conversation_id == conv.id)
                    .order_by(Message.created_at.asc())
                )
            )
            .scalars()
            .all()
        )
        return conv, history

    title = query.strip()[:80] or "New Knowledge Session"
    conv = Conversation(
        org_id=user.org_id,
        user_id=user.id,
        title=title,
        collection_ids=[str(cid) for cid in scoped_ids],
    )
    db.add(conv)
    await db.flush()
    return conv, []


async def ask_knowledge(
    db: AsyncSession,
    *,
    user: User,
    query: str,
    conversation_id: uuid.UUID | None = None,
    collection_ids: list[uuid.UUID] | None = None,
    top_k: int | None = None,
    ip_address: str | None = None,
    embedder: EmbeddingProvider | None = None,
    reranker: RerankerProvider | None = None,
    llm: LLMProvider | None = None,
) -> tuple[Conversation, Message, list[CitationOut]]:
    """Execute permission-filtered RAG, persist turn, and return grounded response."""
    effective_top_k, strict_mode = await _resolve_org_rag_prefs(db, user.org_id, top_k)
    scoped_ids, citations = await retrieve_and_rerank(
        db,
        user=user,
        query=query,
        collection_ids=collection_ids,
        top_k=effective_top_k,
        embedder=embedder,
        reranker=reranker,
    )
    conv, history = await _get_or_create_conversation(
        db,
        user=user,
        conversation_id=conversation_id,
        query=query,
        scoped_ids=scoped_ids,
    )

    user_msg = Message(
        conversation_id=conv.id,
        org_id=user.org_id,
        role="user",
        content=query,
        citations=[],
        model_used="",
    )
    db.add(user_msg)

    llm_backend = llm or get_llm_provider()
    model_name = _active_model_name(llm_backend)

    sys_prompt = (
        SYSTEM_PROMPT
        if strict_mode
        else "You are NexusIQ, a helpful enterprise assistant. Prefer citing sources like [1]."
    )
    prompt = _format_rag_prompt(query, citations, history)
    answer = await llm_backend.generate(sys_prompt, prompt)

    serialized_citations = [cit.model_dump() for cit in citations]
    assistant_msg = Message(
        conversation_id=conv.id,
        org_id=user.org_id,
        role="assistant",
        content=answer,
        citations=serialized_citations,
        model_used=model_name,
    )
    db.add(assistant_msg)

    await record_audit_event(
        db,
        org_id=user.org_id,
        actor_user_id=user.id,
        action="knowledge.query",
        resource_type="conversation",
        resource_id=str(conv.id),
        details={"scoped_collections": len(scoped_ids), "citations": len(citations)},
        ip_address=ip_address,
    )
    await db.commit()
    await db.refresh(conv)
    await db.refresh(assistant_msg)
    return conv, assistant_msg, citations


async def stream_knowledge(
    db: AsyncSession,
    *,
    user: User,
    query: str,
    conversation_id: uuid.UUID | None = None,
    collection_ids: list[uuid.UUID] | None = None,
    top_k: int | None = None,
    ip_address: str | None = None,
    embedder: EmbeddingProvider | None = None,
    reranker: RerankerProvider | None = None,
    llm: LLMProvider | None = None,
) -> AsyncIterator[dict[str, object]]:
    """Stream citations and incremental answer tokens, then persist the conversation turn."""
    effective_top_k, strict_mode = await _resolve_org_rag_prefs(db, user.org_id, top_k)
    scoped_ids, citations = await retrieve_and_rerank(
        db,
        user=user,
        query=query,
        collection_ids=collection_ids,
        top_k=effective_top_k,
        embedder=embedder,
        reranker=reranker,
    )
    conv, history = await _get_or_create_conversation(
        db,
        user=user,
        conversation_id=conversation_id,
        query=query,
        scoped_ids=scoped_ids,
    )

    user_msg = Message(
        conversation_id=conv.id,
        org_id=user.org_id,
        role="user",
        content=query,
        citations=[],
        model_used="",
    )
    db.add(user_msg)
    await db.flush()

    serialized_citations = [cit.model_dump() for cit in citations]
    yield {
        "event": "citations",
        "data": {
            "conversation_id": str(conv.id),
            "conversation_title": conv.title,
            "citations": serialized_citations,
        },
    }

    llm_backend = llm or get_llm_provider()
    model_name = _active_model_name(llm_backend)
    sys_prompt = (
        SYSTEM_PROMPT
        if strict_mode
        else "You are NexusIQ, a helpful enterprise assistant. Prefer citing sources like [1]."
    )
    prompt = _format_rag_prompt(query, citations, history)

    chunks: list[str] = []
    async for token in llm_backend.stream(sys_prompt, prompt):
        chunks.append(token)
        yield {"event": "token", "data": {"token": token}}

    full_answer = "".join(chunks)
    assistant_msg = Message(
        conversation_id=conv.id,
        org_id=user.org_id,
        role="assistant",
        content=full_answer,
        citations=serialized_citations,
        model_used=model_name,
    )
    db.add(assistant_msg)
    await record_audit_event(
        db,
        org_id=user.org_id,
        actor_user_id=user.id,
        action="knowledge.query.stream",
        resource_type="conversation",
        resource_id=str(conv.id),
        details={"scoped_collections": len(scoped_ids), "citations": len(citations)},
        ip_address=ip_address,
    )
    await db.commit()
    await db.refresh(assistant_msg)

    yield {
        "event": "done",
        "data": {
            "conversation_id": str(conv.id),
            "message_id": str(assistant_msg.id),
            "model_used": model_name,
        },
    }


async def list_conversations(db: AsyncSession, *, user: User) -> list[Conversation]:
    stmt = (
        select(Conversation)
        .where(Conversation.org_id == user.org_id, Conversation.user_id == user.id)
        .order_by(desc(Conversation.updated_at))
    )
    return list((await db.execute(stmt)).scalars().all())


async def get_conversation_detail(
    db: AsyncSession,
    *,
    user: User,
    conversation_id: uuid.UUID,
) -> tuple[Conversation, list[Message]]:
    conv = (
        await db.execute(
            select(Conversation).where(
                Conversation.id == conversation_id,
                Conversation.org_id == user.org_id,
                Conversation.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if conv is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        )

    messages = list(
        (
            await db.execute(
                select(Message)
                .where(Message.conversation_id == conv.id)
                .order_by(Message.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    return conv, messages


async def delete_conversation(
    db: AsyncSession,
    *,
    user: User,
    conversation_id: uuid.UUID,
) -> None:
    conv = (
        await db.execute(
            select(Conversation).where(
                Conversation.id == conversation_id,
                Conversation.org_id == user.org_id,
                Conversation.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if conv is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        )
    await db.delete(conv)
    await db.commit()
