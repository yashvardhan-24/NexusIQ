import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.db.models import AccessLevel, CollectionVisibility, UserRole


class CreateCollectionRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    description: str = Field(default="", max_length=1000)
    visibility: CollectionVisibility = CollectionVisibility.ORG_WIDE


class GrantPermissionRequest(BaseModel):
    user_id: uuid.UUID | None = None
    role: UserRole | None = None
    access_level: AccessLevel = AccessLevel.READ

    @model_validator(mode="after")
    def validate_principal(self) -> "GrantPermissionRequest":
        if self.user_id is None and self.role is None:
            raise ValueError("Either user_id or role must be specified.")
        if self.user_id is not None and self.role is not None:
            raise ValueError("Specify either user_id or role, not both.")
        return self


class CollectionPermissionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    collection_id: uuid.UUID
    user_id: uuid.UUID | None
    role: str | None
    access_level: AccessLevel
    created_at: datetime


class CollectionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    org_id: uuid.UUID
    name: str
    description: str
    visibility: CollectionVisibility
    created_by: uuid.UUID | None
    created_at: datetime
