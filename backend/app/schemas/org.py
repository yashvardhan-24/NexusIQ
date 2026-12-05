import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.db.models import UserRole


class CreateMemberRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=160)
    password: str = Field(min_length=8, max_length=128)
    role: UserRole = UserRole.EMPLOYEE


class UpdateMemberRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=160)
    role: UserRole | None = None
    is_active: bool | None = None


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    org_id: uuid.UUID
    actor_user_id: uuid.UUID | None
    action: str
    resource_type: str
    resource_id: str
    details: dict[str, object]
    ip_address: str | None
    created_at: datetime


class OrgAnalyticsOut(BaseModel):
    total_members: int
    active_members: int
    total_collections: int
    restricted_collections: int
    total_documents: int
    indexed_documents: int
    failed_documents: int
    total_chunks: int
    total_conversations: int
    total_messages: int
    total_research_jobs: int
    completed_research_jobs: int
    total_agents: int
    total_agent_runs: int
    audit_events_count: int


class OrgIntegrationsOut(BaseModel):
    llm_provider: str
    llm_model: str
    llm_api_key_configured: bool
    embedding_provider: str
    embedding_model: str
    reranker_provider: str
    storage_provider: str
    ingestion_mode: str
    default_top_k: int
    strict_citation_mode: bool
    retention_days: int


class UpdateOrgIntegrationsRequest(BaseModel):
    default_top_k: int | None = Field(default=None, ge=1, le=20)
    strict_citation_mode: bool | None = None
    retention_days: int | None = Field(default=None, ge=7, le=3650)
