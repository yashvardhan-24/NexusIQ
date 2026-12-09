from pathlib import Path

import pytest
from alembic.config import Config
from httpx import AsyncClient
from pydantic import ValidationError

from alembic import command
from app.core.config import Settings, get_settings
from app.db.session import normalize_async_database_url
from app.providers.storage import LocalStorageProvider


def test_production_config_rejects_weak_secrets_and_wildcard_cors() -> None:
    with pytest.raises(ValidationError):
        Settings(app_env="production", jwt_secret_key="dev-only-insecure-secret-change-me")

    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            jwt_secret_key="a" * 48,
            cors_origins="*",
        )

    valid = Settings(
        app_env="production",
        jwt_secret_key="x" * 64,
        cors_origins="https://app.nexusiq.example",
    )
    assert valid.cors_origin_list == ["https://app.nexusiq.example"]


async def test_tampered_and_wrong_type_tokens_rejected(client: AsyncClient) -> None:
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "org_name": "Sec Org",
            "org_slug": "sec-org",
            "full_name": "Admin",
            "email": "admin@sec.io",
            "password": "StrongPass123!",
        },
    )
    assert reg.status_code == 201
    refresh_token = reg.json()["refresh_token"]

    # Refresh token cannot be used as access token
    wrong_type = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {refresh_token}"},
    )
    assert wrong_type.status_code == 401

    # Tampered token rejected
    tampered = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer invalid.jwt.token"},
    )
    assert tampered.status_code == 401


async def test_auth_rate_limiting_returns_429(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AUTH_RATE_LIMIT_PER_MINUTE", "2")
    get_settings.cache_clear()
    try:
        for _ in range(2):
            res = await client.post(
                "/api/v1/auth/login",
                json={"org_slug": "missing", "email": "x@y.com", "password": "wrong"},
            )
            assert res.status_code == 401

        blocked = await client.post(
            "/api/v1/auth/login",
            json={"org_slug": "missing", "email": "x@y.com", "password": "wrong"},
        )
        assert blocked.status_code == 429
        assert "Retry-After" in blocked.headers
    finally:
        get_settings.cache_clear()


async def test_local_storage_blocks_path_traversal(tmp_path: Path) -> None:
    storage = LocalStorageProvider(tmp_path)
    with pytest.raises(ValueError, match="Invalid storage key"):
        await storage.put_object("../../escape.txt", b"bad", "text/plain")


def test_alembic_migrations_upgrade_and_downgrade_cleanly(tmp_path: Path) -> None:
    db_file = tmp_path / "alembic_verify.db"
    backend_dir = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", f"sqlite+aiosqlite:///{db_file.as_posix()}")

    command.upgrade(alembic_cfg, "head")
    command.downgrade(alembic_cfg, "base")


def test_normalize_async_database_url_for_managed_postgres() -> None:
    neon_url = "postgres://user:pass@ep-demo.aws.neon.tech/neondb?sslmode=require&channel_binding=require"
    normalized = normalize_async_database_url(neon_url)
    assert normalized == "postgresql+asyncpg://user:pass@ep-demo.aws.neon.tech/neondb?ssl=require"
    assert normalize_async_database_url("sqlite+aiosqlite:///./local.db") == "sqlite+aiosqlite:///./local.db"
