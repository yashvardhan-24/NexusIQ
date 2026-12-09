import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Request, status

from app.api.deps import AuditReaderUser, CurrentUser, DbSession, OrgAdminUser
from app.schemas.auth import (
    InviteMemberRequest,
    InviteMemberResponse,
    OrganizationOut,
    UserOut,
)
from app.schemas.org import (
    AuditLogOut,
    CreateMemberRequest,
    OrgAnalyticsOut,
    OrgIntegrationsOut,
    UpdateMemberRequest,
    UpdateOrgIntegrationsRequest,
)
from app.services import auth_service, org_service

router = APIRouter(prefix="/org", tags=["organization"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.get("/me", response_model=OrganizationOut)
async def get_my_organization(
    current_user: CurrentUser,
    db: DbSession,
) -> OrganizationOut:
    """Return the authenticated user's organization."""
    org = await org_service.get_organization(db, current_user.org_id)
    return OrganizationOut.model_validate(org)


@router.get("/members", response_model=list[UserOut])
async def list_org_members(
    current_user: AuditReaderUser,
    db: DbSession,
) -> list[UserOut]:
    """List all members belonging to the caller's organization."""
    members = await org_service.list_members(db, current_user.org_id)
    return [UserOut.model_validate(member) for member in members]


@router.post("/members", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def create_org_member(
    payload: CreateMemberRequest,
    request: Request,
    current_user: OrgAdminUser,
    db: DbSession,
) -> UserOut:
    """Provision a new member in the caller's organization."""
    member = await org_service.create_member(
        db,
        org_id=current_user.org_id,
        actor_user_id=current_user.id,
        payload=payload,
        ip_address=_client_ip(request),
    )
    return UserOut.model_validate(member)


@router.post(
    "/invitations",
    response_model=InviteMemberResponse,
    status_code=status.HTTP_201_CREATED,
)
async def invite_org_member(
    payload: InviteMemberRequest,
    request: Request,
    current_user: OrgAdminUser,
    db: DbSession,
) -> InviteMemberResponse:
    """Send an email invitation to join the caller's organization."""
    invite = await auth_service.invite_member(
        db,
        org_id=current_user.org_id,
        actor_user_id=current_user.id,
        email=payload.email,
        role=payload.role,
        ip_address=_client_ip(request),
    )
    return InviteMemberResponse.model_validate(invite, from_attributes=True)


@router.patch("/members/{member_id}", response_model=UserOut)
async def update_org_member(
    member_id: uuid.UUID,
    payload: UpdateMemberRequest,
    request: Request,
    current_user: OrgAdminUser,
    db: DbSession,
) -> UserOut:
    """Update role, name, or active status for a member in the caller's organization."""
    member = await org_service.update_member(
        db,
        org_id=current_user.org_id,
        actor_user_id=current_user.id,
        member_id=member_id,
        payload=payload,
        ip_address=_client_ip(request),
    )
    return UserOut.model_validate(member)


@router.get("/audit-logs", response_model=list[AuditLogOut])
async def get_audit_logs(
    current_user: AuditReaderUser,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    action: Annotated[str | None, Query()] = None,
    resource_type: Annotated[str | None, Query()] = None,
) -> list[AuditLogOut]:
    """Return recent audit log entries scoped to the caller's organization."""
    logs = await org_service.list_audit_logs(
        db,
        org_id=current_user.org_id,
        limit=limit,
        action=action,
        resource_type=resource_type,
    )
    return [AuditLogOut.model_validate(entry) for entry in logs]


@router.get("/analytics", response_model=OrgAnalyticsOut)
async def get_analytics(
    current_user: AuditReaderUser,
    db: DbSession,
) -> OrgAnalyticsOut:
    """Return organization-scoped document, retrieval, research, and agent metrics."""
    return await org_service.get_org_analytics(db, org_id=current_user.org_id)


@router.get("/integrations", response_model=OrgIntegrationsOut)
async def get_integrations(
    current_user: AuditReaderUser,
    db: DbSession,
) -> OrgIntegrationsOut:
    """Return active AI/storage provider configuration and org governance settings."""
    return await org_service.get_org_integrations(db, org_id=current_user.org_id)


@router.patch("/integrations", response_model=OrgIntegrationsOut)
async def update_integrations(
    payload: UpdateOrgIntegrationsRequest,
    request: Request,
    current_user: OrgAdminUser,
    db: DbSession,
) -> OrgIntegrationsOut:
    """Update organization governance and retrieval defaults."""
    return await org_service.update_org_integrations(
        db,
        org_id=current_user.org_id,
        actor_user_id=current_user.id,
        payload=payload,
        ip_address=_client_ip(request),
    )
