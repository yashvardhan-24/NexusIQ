import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from app.core.config import get_settings

_password_hasher = PasswordHasher()


class TokenError(Exception):
    """Raised when a JWT cannot be decoded or fails validation."""


@dataclass(frozen=True)
class TokenPayload:
    user_id: uuid.UUID
    org_id: uuid.UUID
    role: str
    token_type: Literal["access", "refresh"]


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _password_hasher.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2id hash."""
    try:
        return _password_hasher.verify(password_hash, plain_password)
    except VerifyMismatchError:
        return False


def _create_token(
    user_id: uuid.UUID,
    org_id: uuid.UUID,
    role: str,
    token_type: Literal["access", "refresh"],
    expires_delta: timedelta,
) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "org_id": str(org_id),
        "role": role,
        "type": token_type,
        "iat": now,
        "exp": now + expires_delta,
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def create_access_token(user_id: uuid.UUID, org_id: uuid.UUID, role: str) -> str:
    settings = get_settings()
    return _create_token(
        user_id=user_id,
        org_id=org_id,
        role=role,
        token_type="access",
        expires_delta=timedelta(minutes=settings.access_token_expire_minutes),
    )


def create_refresh_token(user_id: uuid.UUID, org_id: uuid.UUID, role: str) -> str:
    settings = get_settings()
    return _create_token(
        user_id=user_id,
        org_id=org_id,
        role=role,
        token_type="refresh",
        expires_delta=timedelta(days=settings.refresh_token_expire_days),
    )


def decode_token(token: str, expected_type: Literal["access", "refresh"]) -> TokenPayload:
    """Decode and validate a JWT access or refresh token."""
    settings = get_settings()
    try:
        raw = jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
    except jwt.PyJWTError as exc:
        raise TokenError("Invalid or expired token.") from exc

    if raw.get("type") != expected_type:
        raise TokenError("Unexpected token type.")

    try:
        return TokenPayload(
            user_id=uuid.UUID(str(raw["sub"])),
            org_id=uuid.UUID(str(raw["org_id"])),
            role=str(raw["role"]),
            token_type=expected_type,
        )
    except (KeyError, ValueError) as exc:
        raise TokenError("Malformed token claims.") from exc
