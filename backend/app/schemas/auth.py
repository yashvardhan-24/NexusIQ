import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.db.models import UserRole


class RegisterOrgRequest(BaseModel):
    org_name: str = Field(min_length=2, max_length=160)
    org_slug: str = Field(min_length=2, max_length=80, pattern=r"^[a-z0-9-]+$")
    full_name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    org_slug: str = Field(min_length=2, max_length=80)
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=10)


class OrganizationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    created_at: datetime


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    org_id: uuid.UUID
    email: str
    full_name: str
    role: UserRole
    is_active: bool
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: UserOut
    organization: OrganizationOut


class GoogleOAuthUrlResponse(BaseModel):
    url: str
    configured: bool


class GoogleOAuthCallbackRequest(BaseModel):
    code: str = Field(min_length=4)
    state: str = Field(min_length=10)


class InviteMemberRequest(BaseModel):
    email: EmailStr
    role: UserRole = UserRole.EMPLOYEE


class InviteMemberResponse(BaseModel):
    id: uuid.UUID
    email: str
    role: UserRole
    expires_at: datetime


class AcceptInviteRequest(BaseModel):
    token: str = Field(min_length=16)
    full_name: str = Field(min_length=2, max_length=160)
    password: str = Field(min_length=8, max_length=128)


class ForgotPasswordRequest(BaseModel):
    org_slug: str = Field(min_length=2, max_length=80)
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=16)
    new_password: str = Field(min_length=8, max_length=128)


class StatusMessageResponse(BaseModel):
    message: str
