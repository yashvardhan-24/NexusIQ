import asyncio
import os
import uuid

import pytest
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from alembic import command
from app.db.models import (
    Collection,
    CollectionVisibility,
    Document,
    DocumentChunk,
    DocumentStatus,
    Organization,
)
from app.db.session import apply_tenant_rls_context
from app.services.rag_service import _hybrid_postgres


def _get_pg_url() -> str | None:
    return os.getenv("POSTGRES_TEST_DATABASE_URL")


@pytest.mark.asyncio
async def test_postgres_pgvector_hybrid_and_rls_isolation() -> None:
    """Verify pgvector cosine retrieval and RLS tenant isolation against real PostgreSQL."""
    pg_url = _get_pg_url()
    if not pg_url:
        pytest.skip("POSTGRES_TEST_DATABASE_URL is not configured")

    bootstrap_engine = create_async_engine(pg_url, echo=False)
    async with bootstrap_engine.begin() as conn:
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS pgcrypto"))
    await bootstrap_engine.dispose()

    alembic_cfg = Config("alembic.ini")
    alembic_cfg.set_main_option("sqlalchemy.url", pg_url)
    await asyncio.to_thread(command.upgrade, alembic_cfg, "head")

    engine = create_async_engine(pg_url, echo=False)
    factory = async_sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)

    org_a_id = uuid.uuid4()
    org_b_id = uuid.uuid4()
    col_a_id = uuid.uuid4()
    col_b_id = uuid.uuid4()
    doc_a_id = uuid.uuid4()
    doc_b_id = uuid.uuid4()

    vec_a = [1.0] + [0.0] * 1535
    vec_b = [0.0, 1.0] + [0.0] * 1534

    try:
        async with factory() as session:
            session.add_all(
                [
                    Organization(id=org_a_id, name="PG Org A", slug=f"pg-a-{org_a_id.hex[:6]}"),
                    Organization(id=org_b_id, name="PG Org B", slug=f"pg-b-{org_b_id.hex[:6]}"),
                ]
            )
            await session.flush()
            session.add_all(
                [
                    Collection(
                        id=col_a_id,
                        org_id=org_a_id,
                        name="HR A",
                        visibility=CollectionVisibility.ORG_WIDE.value,
                    ),
                    Collection(
                        id=col_b_id,
                        org_id=org_b_id,
                        name="HR B",
                        visibility=CollectionVisibility.ORG_WIDE.value,
                    ),
                ]
            )
            await session.flush()
            session.add_all(
                [
                    Document(
                        id=doc_a_id,
                        org_id=org_a_id,
                        collection_id=col_a_id,
                        title="Alpha Leave Policy",
                        filename="alpha.md",
                        mime_type="text/markdown",
                        storage_key=f"{org_a_id}/alpha.md",
                        checksum_sha256="a" * 64,
                        size_bytes=120,
                        status=DocumentStatus.INDEXED.value,
                        chunk_count=1,
                    ),
                    Document(
                        id=doc_b_id,
                        org_id=org_b_id,
                        collection_id=col_b_id,
                        title="Beta Leave Policy",
                        filename="beta.md",
                        mime_type="text/markdown",
                        storage_key=f"{org_b_id}/beta.md",
                        checksum_sha256="b" * 64,
                        size_bytes=120,
                        status=DocumentStatus.INDEXED.value,
                        chunk_count=1,
                    ),
                ]
            )
            await session.flush()
            session.add_all(
                [
                    DocumentChunk(
                        org_id=org_a_id,
                        document_id=doc_a_id,
                        collection_id=col_a_id,
                        chunk_index=0,
                        page_number=1,
                        section_title="Leave",
                        content="Alpha employees receive 24 annual leave days.",
                        token_count=7,
                        embedding=vec_a,
                    ),
                    DocumentChunk(
                        org_id=org_b_id,
                        document_id=doc_b_id,
                        collection_id=col_b_id,
                        chunk_index=0,
                        page_number=1,
                        section_title="Leave",
                        content="Beta employees receive 12 annual leave days.",
                        token_count=7,
                        embedding=vec_b,
                    ),
                ]
            )
            await session.commit()

        async with factory() as session:
            results_a = await _hybrid_postgres(
                session,
                org_id=org_a_id,
                scoped_ids=[col_a_id],
                query="annual leave days",
                query_vec=vec_a,
                limit=5,
            )
            assert len(results_a) == 1
            assert results_a[0].metadata["document_id"] == str(doc_a_id)

        # Verify RLS enforcement under a non-superuser role inside a rolled-back tx
        async with factory() as session:
            assert isinstance(session, AsyncSession)
            await session.execute(
                text(
                    "DO $$ BEGIN "
                    "IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'ekp_rls_verify') THEN "
                    "CREATE ROLE ekp_rls_verify NOSUPERUSER NOBYPASSRLS; "
                    "END IF; END $$;"
                )
            )
            await session.execute(text("GRANT USAGE ON SCHEMA public TO ekp_rls_verify"))
            await session.execute(text("GRANT SELECT ON documents, document_chunks TO ekp_rls_verify"))
            await session.execute(text("SET LOCAL ROLE ekp_rls_verify"))

            await apply_tenant_rls_context(session, org_a_id)
            count_a = (await session.execute(text("SELECT count(*) FROM documents"))).scalar_one()
            assert count_a == 1

            await apply_tenant_rls_context(session, uuid.uuid4())
            count_other = (await session.execute(text("SELECT count(*) FROM documents"))).scalar_one()
            assert count_other == 0
            await session.rollback()
    finally:
        async with factory() as session:
            await session.execute(
                text("DELETE FROM organizations WHERE id IN (:a, :b)"),
                {"a": org_a_id, "b": org_b_id},
            )
            await session.commit()
        await engine.dispose()
