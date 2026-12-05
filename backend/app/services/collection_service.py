import uuid

from fastapi import HTTPException, status
from sqlalchemy import exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    Collection,
    CollectionPermission,
    CollectionVisibility,
    User,
    UserRole,
)
from app.schemas.collection import CreateCollectionRequest, GrantPermissionRequest
from app.services.audit_service import record_audit_event


def _permitted_collections_query(user: User):  # type: ignore[no-untyped-def]
    """Build SQL query for collections accessible to the given user within their org."""
    if user.role == UserRole.ORG_ADMIN.value:
        return select(Collection).where(Collection.org_id == user.org_id)

    has_explicit_acl = exists(
        select(CollectionPermission.id).where(
            CollectionPermission.collection_id == Collection.id,
            or_(
                CollectionPermission.user_id == user.id,
                CollectionPermission.role == user.role,
            ),
        )
    )
    return select(Collection).where(
        Collection.org_id == user.org_id,
        or_(
            Collection.visibility == CollectionVisibility.ORG_WIDE.value,
            has_explicit_acl,
        ),
    )


async def list_permitted_collections(db: AsyncSession, user: User) -> list[Collection]:
    """Return all collections in the user's org that they are authorized to read."""
    stmt = _permitted_collections_query(user).order_by(Collection.created_at.asc())
    return list((await db.execute(stmt)).scalars().all())


async def get_permitted_collection_ids(db: AsyncSession, user: User) -> list[uuid.UUID]:
    """Resolve permitted collection UUIDs for pre-retrieval database filtering."""
    collections = await list_permitted_collections(db, user)
    return [c.id for c in collections]


async def create_collection(
    db: AsyncSession,
    *,
    user: User,
    payload: CreateCollectionRequest,
    ip_address: str | None = None,
) -> Collection:
    name_clean = payload.name.strip()
    existing = (
        await db.execute(
            select(Collection).where(Collection.org_id == user.org_id, Collection.name == name_clean)
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A collection with this name already exists.",
        )

    collection = Collection(
        org_id=user.org_id,
        name=name_clean,
        description=payload.description.strip(),
        visibility=payload.visibility.value,
        created_by=user.id,
    )
    db.add(collection)
    await db.flush()

    await record_audit_event(
        db,
        org_id=user.org_id,
        actor_user_id=user.id,
        action="collection.created",
        resource_type="collection",
        resource_id=str(collection.id),
        details={"name": collection.name, "visibility": collection.visibility},
        ip_address=ip_address,
    )
    await db.commit()
    await db.refresh(collection)
    return collection


async def _get_org_collection(
    db: AsyncSession,
    org_id: uuid.UUID,
    collection_id: uuid.UUID,
) -> Collection:
    collection = (
        await db.execute(
            select(Collection).where(Collection.id == collection_id, Collection.org_id == org_id)
        )
    ).scalar_one_or_none()
    if collection is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Collection not found.")
    return collection


async def list_collection_permissions(
    db: AsyncSession,
    *,
    org_id: uuid.UUID,
    collection_id: uuid.UUID,
) -> list[CollectionPermission]:
    await _get_org_collection(db, org_id, collection_id)
    stmt = select(CollectionPermission).where(CollectionPermission.collection_id == collection_id)
    return list((await db.execute(stmt)).scalars().all())


async def grant_collection_permission(
    db: AsyncSession,
    *,
    actor: User,
    collection_id: uuid.UUID,
    payload: GrantPermissionRequest,
    ip_address: str | None = None,
) -> CollectionPermission:
    collection = await _get_org_collection(db, actor.org_id, collection_id)

    if payload.user_id is not None:
        target_user = (
            await db.execute(
                select(User).where(User.id == payload.user_id, User.org_id == actor.org_id)
            )
        ).scalar_one_or_none()
        if target_user is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Target user not found in organization.",
            )

    permission = CollectionPermission(
        collection_id=collection.id,
        user_id=payload.user_id,
        role=payload.role.value if payload.role is not None else None,
        access_level=payload.access_level.value,
    )
    db.add(permission)
    await db.flush()

    await record_audit_event(
        db,
        org_id=actor.org_id,
        actor_user_id=actor.id,
        action="collection.permission.granted",
        resource_type="collection",
        resource_id=str(collection.id),
        details={
            "user_id": str(payload.user_id) if payload.user_id else None,
            "role": payload.role.value if payload.role else None,
            "access_level": payload.access_level.value,
        },
        ip_address=ip_address,
    )
    await db.commit()
    await db.refresh(permission)
    return permission


async def revoke_collection_permission(
    db: AsyncSession,
    *,
    actor: User,
    collection_id: uuid.UUID,
    permission_id: uuid.UUID,
    ip_address: str | None = None,
) -> None:
    await _get_org_collection(db, actor.org_id, collection_id)
    perm = (
        await db.execute(
            select(CollectionPermission).where(
                CollectionPermission.id == permission_id,
                CollectionPermission.collection_id == collection_id,
            )
        )
    ).scalar_one_or_none()
    if perm is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Permission not found.")

    await db.delete(perm)
    await record_audit_event(
        db,
        org_id=actor.org_id,
        actor_user_id=actor.id,
        action="collection.permission.revoked",
        resource_type="collection",
        resource_id=str(collection_id),
        details={"permission_id": str(permission_id)},
        ip_address=ip_address,
    )
    await db.commit()
