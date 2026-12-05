import uuid

from fastapi import HTTPException, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.db.models import AuditLog, Organization, User
from app.schemas.org import CreateMemberRequest, UpdateMemberRequest
from app.services.audit_service import record_audit_event


async def get_organization(db: AsyncSession, org_id: uuid.UUID) -> Organization:
    org = (await db.execute(select(Organization).where(Organization.id == org_id))).scalar_one_or_none()
    if org is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found.")
    return org


async def list_members(db: AsyncSession, org_id: uuid.UUID) -> list[User]:
    stmt = select(User).where(User.org_id == org_id).order_by(User.created_at.asc())
    return list((await db.execute(stmt)).scalars().all())


async def create_member(
    db: AsyncSession,
    *,
    org_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    payload: CreateMemberRequest,
    ip_address: str | None = None,
) -> User:
    email_normalized = payload.email.strip().lower()
    existing = (
        await db.execute(select(User).where(User.org_id == org_id, User.email == email_normalized))
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A member with this email already exists in the organization.",
        )

    member = User(
        org_id=org_id,
        email=email_normalized,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        role=payload.role.value,
        is_active=True,
    )
    db.add(member)
    await db.flush()

    await record_audit_event(
        db,
        org_id=org_id,
        actor_user_id=actor_user_id,
        action="member.created",
        resource_type="user",
        resource_id=str(member.id),
        details={"email": member.email, "role": member.role},
        ip_address=ip_address,
    )
    await db.commit()
    await db.refresh(member)
    return member


async def update_member(
    db: AsyncSession,
    *,
    org_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    member_id: uuid.UUID,
    payload: UpdateMemberRequest,
    ip_address: str | None = None,
) -> User:
    member = (
        await db.execute(select(User).where(User.id == member_id, User.org_id == org_id))
    ).scalar_one_or_none()
    if member is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found.")

    changes: dict[str, object] = {}
    if payload.full_name is not None:
        member.full_name = payload.full_name.strip()
        changes["full_name"] = member.full_name
    if payload.role is not None:
        member.role = payload.role.value
        changes["role"] = member.role
    if payload.is_active is not None:
        if member.id == actor_user_id and not payload.is_active:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="You cannot deactivate your own account.",
            )
        member.is_active = payload.is_active
        changes["is_active"] = member.is_active

    await record_audit_event(
        db,
        org_id=org_id,
        actor_user_id=actor_user_id,
        action="member.updated",
        resource_type="user",
        resource_id=str(member.id),
        details=changes,
        ip_address=ip_address,
    )
    await db.commit()
    await db.refresh(member)
    return member


async def list_audit_logs(
    db: AsyncSession,
    *,
    org_id: uuid.UUID,
    limit: int = 50,
) -> list[AuditLog]:
    stmt = (
        select(AuditLog)
        .where(AuditLog.org_id == org_id)
        .order_by(desc(AuditLog.created_at))
        .limit(min(limit, 200))
    )
    return list((await db.execute(stmt)).scalars().all())
