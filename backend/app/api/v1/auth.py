from typing import Annotated

from fastapi import APIRouter, Query, Request, status

from app.api.deps import CurrentUser, DbSession
from app.schemas.auth import (
    AcceptInviteRequest,
    ForgotPasswordRequest,
    GoogleOAuthCallbackRequest,
    GoogleOAuthUrlResponse,
    LoginRequest,
    RefreshRequest,
    RegisterOrgRequest,
    ResetPasswordRequest,
    StatusMessageResponse,
    TokenResponse,
    UserOut,
)
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(
    payload: RegisterOrgRequest,
    request: Request,
    db: DbSession,
) -> TokenResponse:
    """Register a new organization and its initial org_admin user."""
    return await auth_service.register_organization(db, payload, ip_address=_client_ip(request))


@router.post("/login", response_model=TokenResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    db: DbSession,
) -> TokenResponse:
    """Authenticate an organization user and return JWT access + refresh tokens."""
    return await auth_service.authenticate_user(db, payload, ip_address=_client_ip(request))


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    payload: RefreshRequest,
    db: DbSession,
) -> TokenResponse:
    """Exchange a valid refresh token for a fresh token pair."""
    return await auth_service.refresh_tokens(db, payload.refresh_token)


@router.get("/me", response_model=UserOut)
async def me(current_user: CurrentUser) -> UserOut:
    """Return the authenticated user's profile."""
    return UserOut.model_validate(current_user)


@router.get("/oauth/google/url", response_model=GoogleOAuthUrlResponse)
async def google_oauth_url(
    org_slug: Annotated[str, Query(min_length=2, max_length=80)],
) -> GoogleOAuthUrlResponse:
    """Return the Google OAuth 2.0 authorization URL for the target workspace."""
    return auth_service.get_google_oauth_url(org_slug)


@router.post("/oauth/google/callback", response_model=TokenResponse)
async def google_oauth_callback(
    payload: GoogleOAuthCallbackRequest,
    request: Request,
    db: DbSession,
) -> TokenResponse:
    """Exchange a Google OAuth authorization code for NexusIQ JWT tokens."""
    return await auth_service.exchange_google_oauth(
        db,
        code=payload.code,
        state=payload.state,
        ip_address=_client_ip(request),
    )


@router.post("/accept-invite", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def accept_invite(
    payload: AcceptInviteRequest,
    request: Request,
    db: DbSession,
) -> TokenResponse:
    """Accept an email invitation and create an organization member account."""
    return await auth_service.accept_invitation(
        db,
        payload=payload,
        ip_address=_client_ip(request),
    )


@router.post("/forgot-password", response_model=StatusMessageResponse)
async def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    db: DbSession,
) -> StatusMessageResponse:
    """Request a password reset link via email (always returns generic status)."""
    await auth_service.request_password_reset(
        db,
        org_slug=payload.org_slug,
        email=payload.email,
        ip_address=_client_ip(request),
    )
    return StatusMessageResponse(
        message="If an active account matches that email, a password reset link has been sent."
    )


@router.post("/reset-password", response_model=StatusMessageResponse)
async def reset_password(
    payload: ResetPasswordRequest,
    request: Request,
    db: DbSession,
) -> StatusMessageResponse:
    """Complete a password reset using a single-use email token."""
    await auth_service.reset_password(
        db,
        token=payload.token,
        new_password=payload.new_password,
        ip_address=_client_ip(request),
    )
    return StatusMessageResponse(message="Password updated successfully.")
