import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.core.config import get_settings

_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def normalize_async_database_url(raw_url: str) -> str:
    """Normalize managed Postgres URLs (e.g. Neon/Supabase) for asyncpg compatibility."""
    if raw_url.startswith("sqlite"):
        return raw_url

    url = raw_url
    if url.startswith("postgres://"):
        url = "postgresql+asyncpg://" + url[len("postgres://") :]
    elif url.startswith("postgresql://"):
        url = "postgresql+asyncpg://" + url[len("postgresql://") :]

    parts = urlsplit(url)
    if not parts.query:
        return url

    params: list[tuple[str, str]] = []
    has_ssl = False
    for key, val in parse_qsl(parts.query, keep_blank_values=True):
        lower = key.lower()
        if lower == "channel_binding":
            continue
        if lower == "ssl":
            has_ssl = True
        if lower == "sslmode":
            if not has_ssl and val.lower() in {"require", "verify-ca", "verify-full"}:
                params.append(("ssl", "require"))
                has_ssl = True
            elif not has_ssl and val.lower() == "disable":
                params.append(("ssl", "disable"))
                has_ssl = True
            continue
        params.append((key, val))

    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(params), parts.fragment))


def get_engine() -> AsyncEngine:
    """Return lazily-initialized async SQLAlchemy engine for long-lived ASGI workers."""
    global _engine
    if _engine is None:
        settings = get_settings()
        _engine = create_async_engine(
            normalize_async_database_url(settings.database_url),
            pool_pre_ping=True,
        )
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Return lazily-initialized async session factory."""
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(
            bind=get_engine(),
            expire_on_commit=False,
            autoflush=False,
        )
    return _session_factory


async def get_db_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency yielding an async database session."""
    factory = get_session_factory()
    async with factory() as session:
        yield session


@asynccontextmanager
async def worker_session() -> AsyncIterator[AsyncSession]:
    """Create a fresh NullPool async engine/session safe for Celery asyncio.run() tasks."""
    settings = get_settings()
    engine = create_async_engine(
        normalize_async_database_url(settings.database_url),
        poolclass=NullPool,
    )
    factory = async_sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)
    try:
        async with factory() as session:
            yield session
    finally:
        await engine.dispose()


async def apply_tenant_rls_context(db: AsyncSession, org_id: uuid.UUID) -> None:
    """Bind transaction-scoped PostgreSQL RLS tenant context when running on Postgres."""
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        await db.execute(
            text("SELECT set_config('app.current_org_id', :org_id, true)"),
            {"org_id": str(org_id)},
        )
