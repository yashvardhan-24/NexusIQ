from fastapi import APIRouter, Request, status

from app.api.deps import CurrentUser, DbSession
from app.schemas.auth import (
    LoginRequest,
    RefreshRequest,
    RegisterOrgRequest,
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
