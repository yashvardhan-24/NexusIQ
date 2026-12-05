import json
import uuid
from collections.abc import AsyncIterator

from fastapi import APIRouter, Request, Response, status
from fastapi.responses import StreamingResponse

from app.api.deps import CurrentUser, DbSession
from app.schemas.knowledge import (
    AskRequest,
    AskResponse,
    CitationOut,
    ConversationDetailOut,
    ConversationSummaryOut,
    MessageOut,
    SearchRequest,
    SearchResponse,
)
from app.services import rag_service

router = APIRouter(prefix="/knowledge", tags=["knowledge-ai"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _to_message_out(msg) -> MessageOut:  # type: ignore[no-untyped-def]
    return MessageOut(
        id=msg.id,
        role=msg.role,
        content=msg.content,
        citations=[CitationOut.model_validate(c) for c in msg.citations],
        model_used=msg.model_used,
        created_at=msg.created_at,
    )


@router.post("/search", response_model=SearchResponse)
async def semantic_search(
    payload: SearchRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> SearchResponse:
    """Execute permission-scoped hybrid retrieval and reranking without LLM generation."""
    scoped_ids, citations = await rag_service.retrieve_and_rerank(
        db,
        user=current_user,
        query=payload.query,
        collection_ids=payload.collection_ids,
        top_k=payload.top_k,
    )
    return SearchResponse(
        query=payload.query,
        scoped_collection_ids=[str(cid) for cid in scoped_ids],
        results=citations,
    )


@router.post("/ask", response_model=AskResponse)
async def ask_question(
    payload: AskRequest,
    request: Request,
    current_user: CurrentUser,
    db: DbSession,
) -> AskResponse:
    """Answer a question grounded in authorized collections with verifiable citations."""
    conv, assistant_msg, citations = await rag_service.ask_knowledge(
        db,
        user=current_user,
        query=payload.query,
        conversation_id=payload.conversation_id,
        collection_ids=payload.collection_ids,
        top_k=payload.top_k,
        ip_address=_client_ip(request),
    )
    return AskResponse(
        conversation_id=conv.id,
        conversation_title=conv.title,
        message=_to_message_out(assistant_msg),
        citations=citations,
    )


@router.post("/ask/stream")
async def ask_question_stream(
    payload: AskRequest,
    request: Request,
    current_user: CurrentUser,
    db: DbSession,
) -> StreamingResponse:
    """Stream citations and response tokens via Server-Sent Events."""
    ip_addr = _client_ip(request)

    async def event_generator() -> AsyncIterator[str]:
        async for event in rag_service.stream_knowledge(
            db,
            user=current_user,
            query=payload.query,
            conversation_id=payload.conversation_id,
            collection_ids=payload.collection_ids,
            top_k=payload.top_k,
            ip_address=ip_addr,
        ):
            yield f"event: {event['event']}\ndata: {json.dumps(event['data'])}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@router.get("/conversations", response_model=list[ConversationSummaryOut])
async def list_conversations(
    current_user: CurrentUser,
    db: DbSession,
) -> list[ConversationSummaryOut]:
    """List Knowledge AI conversations owned by the authenticated user."""
    convs = await rag_service.list_conversations(db, user=current_user)
    return [ConversationSummaryOut.model_validate(conv) for conv in convs]


@router.get("/conversations/{conversation_id}", response_model=ConversationDetailOut)
async def get_conversation(
    conversation_id: uuid.UUID,
    current_user: CurrentUser,
    db: DbSession,
) -> ConversationDetailOut:
    """Fetch a conversation and all persisted turns/citations."""
    conv, messages = await rag_service.get_conversation_detail(
        db,
        user=current_user,
        conversation_id=conversation_id,
    )
    return ConversationDetailOut(
        conversation=ConversationSummaryOut.model_validate(conv),
        messages=[_to_message_out(m) for m in messages],
    )


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(
    conversation_id: uuid.UUID,
    current_user: CurrentUser,
    db: DbSession,
) -> Response:
    """Delete a conversation owned by the authenticated user."""
    await rag_service.delete_conversation(
        db,
        user=current_user,
        conversation_id=conversation_id,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
