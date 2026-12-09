from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_INSECURE_JWT_PREFIX = "dev-only-insecure"


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Enterprise Knowledge & Research Intelligence Platform"
    app_env: Literal["development", "staging", "production", "test"] = "development"
    log_level: str = "INFO"
    api_v1_prefix: str = "/api/v1"
    cors_origins: str = "http://localhost:3000"
    rate_limit_enabled: bool = True
    auth_rate_limit_per_minute: int = 30
    ai_rate_limit_per_minute: int = 60

    jwt_secret_key: str = Field(
        default="dev-only-insecure-secret-change-me",
        description="JWT signing secret; must be overridden in production.",
    )
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7

    database_url: str = "postgresql+asyncpg://ekp:ekp_dev_password@localhost:5432/ekp"
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/1"

    storage_provider: Literal["s3", "local"] = "local"
    local_storage_path: str = "./local_storage"
    s3_endpoint_url: str = "http://localhost:9000"
    s3_access_key: str = "minioadmin"
    s3_secret_key: str = "minioadmin"
    s3_bucket: str = "ekp-documents"
    s3_region: str = "us-east-1"

    ingestion_mode: Literal["inline", "celery"] = "inline"
    max_upload_bytes: int = 25 * 1024 * 1024
    embedding_dimensions: int = 1536

    llm_provider: str = "auto"
    embedding_provider: str = "auto"
    reranker_provider: str = "local_cross_encoder"
    local_reranker_model: str = "Xenova/ms-marco-MiniLM-L-6-v2"
    openai_api_key: str = ""
    openai_chat_model: str = "gpt-4o-mini"
    openai_embedding_model: str = "text-embedding-3-small"
    gemini_api_key: str = ""
    gemini_chat_model: str = "gemini-3.5-flash-lite"
    gemini_embedding_model: str = "gemini-embedding-001"
    cohere_api_key: str = ""

    # OAuth / SSO
    google_oauth_client_id: str = ""
    google_oauth_client_secret: str = ""
    google_oauth_redirect_uri: str = "http://localhost:3000/auth/callback"
    frontend_base_url: str = "http://localhost:3000"

    # Email (console | smtp | resend)
    email_provider: Literal["console", "smtp", "resend"] = "console"
    email_from: str = "noreply@nexusiq.local"
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_use_tls: bool = False
    resend_api_key: str = ""

    # Web search
    web_search_provider: Literal["duckduckgo", "none"] = "duckduckgo"

    @model_validator(mode="after")
    def validate_production_security(self) -> "Settings":
        if self.app_env in {"staging", "production"}:
            if (
                self.jwt_secret_key.startswith(_INSECURE_JWT_PREFIX)
                or "replace-with" in self.jwt_secret_key
                or len(self.jwt_secret_key) < 32
            ):
                raise ValueError(
                    "JWT_SECRET_KEY must be at least 32 characters and non-default in staging/production."
                )
            if "*" in self.cors_origin_list:
                raise ValueError("Wildcard CORS origins are forbidden in staging/production.")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
