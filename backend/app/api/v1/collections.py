import uuid

from fastapi import APIRouter, Request, Response, status

from app.api.deps import CurrentUser, DbSession, KnowledgeEditorUser
from app.schemas.collection import (
    CollectionOut,
    CollectionPermissionOut,
    CreateCollectionRequest,
    GrantPermissionRequest,
)
from app.services import collection_service

router = APIRouter(prefix="/collections", tags=["collections"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.get("", response_model=list[CollectionOut])
async def list_collections(
    current_user: CurrentUser,
    db: DbSession,
) -> list[CollectionOut]:
    """List collections authorized for the authenticated user."""
    collections = await collection_service.list_permitted_collections(db, current_user)
    return [CollectionOut.model_validate(col) for col in collections]


@router.post("", response_model=CollectionOut, status_code=status.HTTP_201_CREATED)
async def create_collection(
    payload: CreateCollectionRequest,
    request: Request,
    current_user: KnowledgeEditorUser,
    db: DbSession,
) -> CollectionOut:
    """Create a new knowledge collection in the user's organization."""
    collection = await collection_service.create_collection(
        db,
        user=current_user,
        payload=payload,
        ip_address=_client_ip(request),
    )
    return CollectionOut.model_validate(collection)


@router.get("/{collection_id}/permissions", response_model=list[CollectionPermissionOut])
async def list_permissions(
    collection_id: uuid.UUID,
    current_user: KnowledgeEditorUser,
    db: DbSession,
) -> list[CollectionPermissionOut]:
    """List explicit ACL grants on a collection."""
    perms = await collection_service.list_collection_permissions(
        db,
        org_id=current_user.org_id,
        collection_id=collection_id,
    )
    return [CollectionPermissionOut.model_validate(perm) for perm in perms]


@router.post(
    "/{collection_id}/permissions",
    response_model=CollectionPermissionOut,
    status_code=status.HTTP_201_CREATED,
)
async def grant_permission(
    collection_id: uuid.UUID,
    payload: GrantPermissionRequest,
    request: Request,
    current_user: KnowledgeEditorUser,
    db: DbSession,
) -> CollectionPermissionOut:
    """Grant a user or role access to a restricted collection."""
    perm = await collection_service.grant_collection_permission(
        db,
        actor=current_user,
        collection_id=collection_id,
        payload=payload,
        ip_address=_client_ip(request),
    )
    return CollectionPermissionOut.model_validate(perm)


@router.delete("/{collection_id}/permissions/{permission_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_permission(
    collection_id: uuid.UUID,
    permission_id: uuid.UUID,
    request: Request,
    current_user: KnowledgeEditorUser,
    db: DbSession,
) -> Response:
    """Revoke an explicit ACL grant from a collection."""
    await collection_service.revoke_collection_permission(
        db,
        actor=current_user,
        collection_id=collection_id,
        permission_id=permission_id,
        ip_address=_client_ip(request),
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
