from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import (
    TokenError,
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.db.models import Collection, CollectionVisibility, Organization, User, UserRole
from app.schemas.auth import (
    LoginRequest,
    OrganizationOut,
    RegisterOrgRequest,
    TokenResponse,
    UserOut,
)
from app.services.audit_service import record_audit_event


def _build_token_response(user: User, org: Organization) -> TokenResponse:
    return TokenResponse(
        access_token=create_access_token(user.id, org.id, user.role),
        refresh_token=create_refresh_token(user.id, org.id, user.role),
        user=UserOut.model_validate(user),
        organization=OrganizationOut.model_validate(org),
    )


async def register_organization(
    db: AsyncSession,
    payload: RegisterOrgRequest,
    ip_address: str | None = None,
) -> TokenResponse:
    """Create a new tenant organization, initial org_admin, and default collection."""
    slug_normalized = payload.org_slug.strip().lower()
    email_normalized = payload.email.strip().lower()

    existing_org = (
        await db.execute(select(Organization).where(Organization.slug == slug_normalized))
    ).scalar_one_or_none()
    if existing_org is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Organization slug is already registered.",
        )

    org = Organization(name=payload.org_name.strip(), slug=slug_normalized)
    db.add(org)
    await db.flush()

    admin_user = User(
        org_id=org.id,
        email=email_normalized,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        role=UserRole.ORG_ADMIN.value,
        is_active=True,
    )
    db.add(admin_user)
    await db.flush()

    default_collection = Collection(
        org_id=org.id,
        name="General Knowledge",
        description="Default organization-wide knowledge collection.",
        visibility=CollectionVisibility.ORG_WIDE.value,
        created_by=admin_user.id,
    )
    db.add(default_collection)

    await record_audit_event(
        db,
        org_id=org.id,
        actor_user_id=admin_user.id,
        action="organization.registered",
        resource_type="organization",
        resource_id=str(org.id),
        details={"slug": org.slug, "admin_email": admin_user.email},
        ip_address=ip_address,
    )
    await db.commit()
    await db.refresh(org)
    await db.refresh(admin_user)
    return _build_token_response(admin_user, org)


async def authenticate_user(
    db: AsyncSession,
    payload: LoginRequest,
    ip_address: str | None = None,
) -> TokenResponse:
    """Authenticate an organization member and issue access/refresh tokens."""
    slug_normalized = payload.org_slug.strip().lower()
    email_normalized = payload.email.strip().lower()

    org = (
        await db.execute(select(Organization).where(Organization.slug == slug_normalized))
    ).scalar_one_or_none()
    if org is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid organization, email, or password.",
        )

    user = (
        await db.execute(
            select(User).where(User.org_id == org.id, User.email == email_normalized)
        )
    ).scalar_one_or_none()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid organization, email, or password.",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is deactivated.",
        )

    await record_audit_event(
        db,
        org_id=org.id,
        actor_user_id=user.id,
        action="auth.login",
        resource_type="user",
        resource_id=str(user.id),
        ip_address=ip_address,
    )
    await db.commit()
    return _build_token_response(user, org)


async def refresh_tokens(db: AsyncSession, refresh_token: str) -> TokenResponse:
    """Validate a refresh token and issue a fresh token pair."""
    try:
        claims = decode_token(refresh_token, expected_type="refresh")
    except TokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc

    org = (
        await db.execute(select(Organization).where(Organization.id == claims.org_id))
    ).scalar_one_or_none()
    user = (
        await db.execute(
            select(User).where(User.id == claims.user_id, User.org_id == claims.org_id)
        )
    ).scalar_one_or_none()
    if org is None or user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account is no longer active.",
        )

    return _build_token_response(user, org)
