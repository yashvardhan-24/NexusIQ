import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class CitationOut(BaseModel):
    index: int
    chunk_id: str
    document_id: str
    document_title: str
    collection_id: str
    collection_name: str
    page_number: int
    section_title: str
    score: float
    excerpt: str


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    collection_ids: list[uuid.UUID] | None = None
    top_k: int | None = Field(default=None, ge=1, le=20)


class SearchResponse(BaseModel):
    query: str
    scoped_collection_ids: list[str]
    results: list[CitationOut]


class AskRequest(BaseModel):
    query: str = Field(min_length=1, max_length=4000)
    conversation_id: uuid.UUID | None = None
    collection_ids: list[uuid.UUID] | None = None
    top_k: int | None = Field(default=None, ge=1, le=12)


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    role: str
    content: str
    citations: list[CitationOut]
    model_used: str
    created_at: datetime


class AskResponse(BaseModel):
    conversation_id: uuid.UUID
    conversation_title: str
    message: MessageOut
    citations: list[CitationOut]


class ConversationSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    collection_ids: list[str]
    created_at: datetime
    updated_at: datetime


class ConversationDetailOut(BaseModel):
    conversation: ConversationSummaryOut
    messages: list[MessageOut]
