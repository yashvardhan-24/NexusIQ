import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

import httpx
import jwt
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import (
    TokenError,
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.db.models import (
    Collection,
    CollectionVisibility,
    InvitationToken,
    Organization,
    PasswordResetToken,
    User,
    UserRole,
)
from app.providers.email import EmailProvider, get_email_provider
from app.schemas.auth import (
    AcceptInviteRequest,
    GoogleOAuthUrlResponse,
    LoginRequest,
    OrganizationOut,
    RegisterOrgRequest,
    TokenResponse,
    UserOut,
)
from app.services.audit_service import record_audit_event


def _hash_opaque_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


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


def get_google_oauth_url(org_slug: str) -> GoogleOAuthUrlResponse:
    settings = get_settings()
    if not settings.google_oauth_client_id.strip():
        return GoogleOAuthUrlResponse(url="", configured=False)

    now = datetime.now(UTC)
    state_token = jwt.encode(
        {
            "org_slug": org_slug.strip().lower(),
            "nonce": secrets.token_urlsafe(16),
            "type": "oauth_state",
            "exp": now + timedelta(minutes=10),
        },
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    params = urlencode(
        {
            "client_id": settings.google_oauth_client_id.strip(),
            "redirect_uri": settings.google_oauth_redirect_uri,
            "response_type": "code",
            "scope": "openid email profile",
            "access_type": "offline",
            "prompt": "select_account",
            "state": state_token,
        }
    )
    return GoogleOAuthUrlResponse(
        url=f"https://accounts.google.com/o/oauth2/v2/auth?{params}",
        configured=True,
    )


def _oauth_http_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=20.0)


async def exchange_google_oauth(
    db: AsyncSession,
    *,
    code: str,
    state: str,
    ip_address: str | None = None,
) -> TokenResponse:
    settings = get_settings()
    if not settings.google_oauth_client_id.strip() or not settings.google_oauth_client_secret.strip():
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail="Google OAuth is not configured on this server.",
        )

    try:
        state_claims = jwt.decode(
            state,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
        if state_claims.get("type") != "oauth_state":
            raise ValueError("Invalid OAuth state type.")
        org_slug = str(state_claims["org_slug"]).strip().lower()
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired OAuth state parameter.",
        ) from exc

    async with _oauth_http_client() as client:
        token_res = await client.post(
            "https://oauth2.googleapis.com/token",
            data={
                "code": code,
                "client_id": settings.google_oauth_client_id.strip(),
                "client_secret": settings.google_oauth_client_secret.strip(),
                "redirect_uri": settings.google_oauth_redirect_uri,
                "grant_type": "authorization_code",
            },
        )
        if token_res.status_code != 200:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Failed to exchange Google authorization code.",
            )
        google_access_token = token_res.json().get("access_token")
        info_res = await client.get(
            "https://www.googleapis.com/oauth2/v3/userinfo",
            headers={"Authorization": f"Bearer {google_access_token}"},
        )
        if info_res.status_code != 200:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Failed to retrieve Google user profile.",
            )
        profile = info_res.json()

    if not profile.get("email_verified") or not profile.get("email"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Google account email must be verified.",
        )

    org = (
        await db.execute(select(Organization).where(Organization.slug == org_slug))
    ).scalar_one_or_none()
    if org is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Target organization workspace not found.",
        )

    email_norm = str(profile["email"]).strip().lower()
    user = (
        await db.execute(select(User).where(User.org_id == org.id, User.email == email_norm))
    ).scalar_one_or_none()
    if user is None:
        user = User(
            org_id=org.id,
            email=email_norm,
            password_hash=hash_password(secrets.token_urlsafe(32)),
            full_name=str(profile.get("name") or email_norm.split("@")[0])[:160],
            role=UserRole.EMPLOYEE.value,
            is_active=True,
        )
        db.add(user)
        await db.flush()
    elif not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is deactivated.",
        )

    await record_audit_event(
        db,
        org_id=org.id,
        actor_user_id=user.id,
        action="auth.oauth_login",
        resource_type="user",
        resource_id=str(user.id),
        details={"provider": "google", "email": email_norm},
        ip_address=ip_address,
    )
    await db.commit()
    return _build_token_response(user, org)


async def invite_member(
    db: AsyncSession,
    *,
    org_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    email: str,
    role: UserRole,
    ip_address: str | None = None,
    email_provider: EmailProvider | None = None,
) -> InvitationToken:
    email_norm = email.strip().lower()
    existing = (
        await db.execute(select(User).where(User.org_id == org_id, User.email == email_norm))
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A user with this email already belongs to the organization.",
        )

    org = (await db.execute(select(Organization).where(Organization.id == org_id))).scalar_one()
    raw_token = secrets.token_urlsafe(32)
    expires_at = datetime.now(UTC) + timedelta(hours=48)

    invite = InvitationToken(
        org_id=org_id,
        email=email_norm,
        role=role.value,
        token_hash=_hash_opaque_token(raw_token),
        invited_by=actor_user_id,
        expires_at=expires_at,
    )
    db.add(invite)
    await db.flush()

    settings = get_settings()
    invite_url = f"{settings.frontend_base_url.rstrip('/')}/login?invite={raw_token}"
    mailer = email_provider or get_email_provider()
    await mailer.send_email(
        to_email=email_norm,
        subject=f"You are invited to {org.name} on NexusIQ",
        text_body=(
            f"You have been invited to join {org.name} ({org.slug}) as '{role.value}'.\n\n"
            f"Accept your invitation here:\n{invite_url}\n\n"
            "This link expires in 48 hours."
        ),
    )

    await record_audit_event(
        db,
        org_id=org_id,
        actor_user_id=actor_user_id,
        action="member.invited",
        resource_type="invitation",
        resource_id=str(invite.id),
        details={"email": email_norm, "role": role.value},
        ip_address=ip_address,
    )
    await db.commit()
    await db.refresh(invite)
    return invite


async def accept_invitation(
    db: AsyncSession,
    *,
    payload: AcceptInviteRequest,
    ip_address: str | None = None,
) -> TokenResponse:
    token_hash = _hash_opaque_token(payload.token.strip())
    invite = (
        await db.execute(select(InvitationToken).where(InvitationToken.token_hash == token_hash))
    ).scalar_one_or_none()
    if invite is None or invite.accepted_at is not None or _as_utc(invite.expires_at) < datetime.now(UTC):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invitation token is invalid or expired.",
        )

    org = (
        await db.execute(select(Organization).where(Organization.id == invite.org_id))
    ).scalar_one()
    existing = (
        await db.execute(
            select(User).where(User.org_id == invite.org_id, User.email == invite.email)
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User already registered in this organization.",
        )

    user = User(
        org_id=invite.org_id,
        email=invite.email,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        role=invite.role,
        is_active=True,
    )
    db.add(user)
    invite.accepted_at = datetime.now(UTC)
    await db.flush()

    await record_audit_event(
        db,
        org_id=org.id,
        actor_user_id=user.id,
        action="member.invite_accepted",
        resource_type="user",
        resource_id=str(user.id),
        ip_address=ip_address,
    )
    await db.commit()
    await db.refresh(user)
    return _build_token_response(user, org)


async def request_password_reset(
    db: AsyncSession,
    *,
    org_slug: str,
    email: str,
    ip_address: str | None = None,
    email_provider: EmailProvider | None = None,
) -> None:
    slug_norm = org_slug.strip().lower()
    email_norm = email.strip().lower()
    org = (
        await db.execute(select(Organization).where(Organization.slug == slug_norm))
    ).scalar_one_or_none()
    if org is None:
        return

    user = (
        await db.execute(select(User).where(User.org_id == org.id, User.email == email_norm))
    ).scalar_one_or_none()
    if user is None or not user.is_active:
        return

    raw_token = secrets.token_urlsafe(32)
    reset_entry = PasswordResetToken(
        org_id=org.id,
        user_id=user.id,
        token_hash=_hash_opaque_token(raw_token),
        expires_at=datetime.now(UTC) + timedelta(hours=1),
    )
    db.add(reset_entry)
    await db.flush()

    settings = get_settings()
    reset_url = f"{settings.frontend_base_url.rstrip('/')}/login?reset={raw_token}"
    mailer = email_provider or get_email_provider()
    await mailer.send_email(
        to_email=email_norm,
        subject=f"Reset your NexusIQ password ({org.name})",
        text_body=(
            f"A password reset was requested for your account in {org.name}.\n\n"
            f"Reset your password here:\n{reset_url}\n\n"
            "This link expires in 1 hour."
        ),
    )
    await record_audit_event(
        db,
        org_id=org.id,
        actor_user_id=user.id,
        action="auth.password_reset_requested",
        resource_type="user",
        resource_id=str(user.id),
        ip_address=ip_address,
    )
    await db.commit()


async def reset_password(
    db: AsyncSession,
    *,
    token: str,
    new_password: str,
    ip_address: str | None = None,
) -> None:
    token_hash = _hash_opaque_token(token.strip())
    entry = (
        await db.execute(
            select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash)
        )
    ).scalar_one_or_none()
    if entry is None or entry.used_at is not None or _as_utc(entry.expires_at) < datetime.now(UTC):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password reset token is invalid or expired.",
        )

    user = (await db.execute(select(User).where(User.id == entry.user_id))).scalar_one()
    user.password_hash = hash_password(new_password)
    entry.used_at = datetime.now(UTC)

    await record_audit_event(
        db,
        org_id=entry.org_id,
        actor_user_id=user.id,
        action="auth.password_reset_completed",
        resource_type="user",
        resource_id=str(user.id),
        ip_address=ip_address,
    )
    await db.commit()
