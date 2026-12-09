import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.db.models import ResearchJobStatus
from app.schemas.knowledge import CitationOut


class CreateResearchJobRequest(BaseModel):
    query: str = Field(min_length=5, max_length=4000)
    title: str | None = Field(default=None, max_length=255)
    collection_ids: list[uuid.UUID] | None = None
    include_web_search: bool = False


class ResearchFindingOut(BaseModel):
    claim: str
    citation_index: int
    source: str
    confidence: str


class ResearchJobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    org_id: uuid.UUID
    user_id: uuid.UUID
    title: str
    query: str
    collection_ids: list[str]
    status: ResearchJobStatus
    progress: int
    plan: dict[str, object]
    findings: list[ResearchFindingOut]
    conflicts: list[str]
    citations: list[CitationOut]
    report_markdown: str
    error_message: str | None
    created_at: datetime
    updated_at: datetime
