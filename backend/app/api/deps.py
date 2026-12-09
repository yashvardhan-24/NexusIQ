from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import TokenError, decode_token
from app.db.models import User, UserRole
from app.db.session import apply_tenant_rls_context, get_db_session

_bearer_scheme = HTTPBearer(auto_error=False)

BearerCredentials = Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)]
DbSession = Annotated[AsyncSession, Depends(get_db_session)]


async def get_current_user(
    credentials: BearerCredentials,
    db: DbSession,
) -> User:
    """Authenticate bearer JWT and return the active database user."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing bearer authorization token.",
        )

    try:
        payload = decode_token(credentials.credentials, expected_type="access")
    except TokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc

    stmt = select(User).where(User.id == payload.user_id, User.org_id == payload.org_id)
    user = (await db.execute(stmt)).scalar_one_or_none()
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is inactive or does not exist.",
        )
    await apply_tenant_rls_context(db, user.org_id)
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_roles(*allowed_roles: UserRole) -> Callable[[CurrentUser], User]:
    """Return a FastAPI dependency enforcing role membership."""
    allowed_values = {role.value for role in allowed_roles}

    async def _guard(current_user: CurrentUser) -> User:
        if current_user.role not in allowed_values:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient role permissions for this operation.",
            )
        return current_user

    return _guard


_require_org_admin = require_roles(UserRole.ORG_ADMIN)
_require_audit_reader = require_roles(UserRole.ORG_ADMIN, UserRole.AUDITOR)
_require_knowledge_editor = require_roles(UserRole.ORG_ADMIN, UserRole.KNOWLEDGE_MANAGER)
_require_research_analyst = require_roles(
    UserRole.ORG_ADMIN,
    UserRole.KNOWLEDGE_MANAGER,
    UserRole.ANALYST,
)

OrgAdminUser = Annotated[User, Depends(_require_org_admin)]
AuditReaderUser = Annotated[User, Depends(_require_audit_reader)]
KnowledgeEditorUser = Annotated[User, Depends(_require_knowledge_editor)]
ResearchAnalystUser = Annotated[User, Depends(_require_research_analyst)]
