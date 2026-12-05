import uuid

from fastapi import APIRouter, Query, Request, status

from app.api.deps import AuditReaderUser, CurrentUser, DbSession, OrgAdminUser
from app.schemas.auth import OrganizationOut, UserOut
from app.schemas.org import AuditLogOut, CreateMemberRequest, UpdateMemberRequest
from app.services import org_service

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
    limit: int = Query(default=50, ge=1, le=200),
) -> list[AuditLogOut]:
    """Return recent audit log entries scoped to the caller's organization."""
    logs = await org_service.list_audit_logs(db, org_id=current_user.org_id, limit=limit)
    return [AuditLogOut.model_validate(entry) for entry in logs]
