import re
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from httpx import AsyncClient

from app.core.config import get_settings
from app.providers.email import clear_test_outbox, get_test_outbox
from app.providers.embeddings import GeminiEmbeddingProvider, get_embedding_provider
from app.providers.llm import GeminiLLMProvider, get_llm_provider
from app.providers.reranker import LocalCrossEncoderReranker, get_reranker_provider


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def test_email_invitation_and_password_reset_flows(client: AsyncClient) -> None:
    clear_test_outbox()
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "org_name": "Invite Org",
            "org_slug": "inv-org",
            "full_name": "Admin",
            "email": "admin@inv.io",
            "password": "StrongPass123!",
        },
    )
    assert reg.status_code == 201
    admin_token = reg.json()["access_token"]

    # Send invitation
    inv = await client.post(
        "/api/v1/org/invitations",
        headers=_auth(admin_token),
        json={"email": "newbie@inv.io", "role": "analyst"},
    )
    assert inv.status_code == 201, inv.text
    outbox = get_test_outbox()
    assert len(outbox) == 1
    match = re.search(r"invite=([A-Za-z0-9_-]+)", outbox[0].text_body)
    assert match is not None
    invite_token = match.group(1)

    # Accept invitation
    accepted = await client.post(
        "/api/v1/auth/accept-invite",
        json={
            "token": invite_token,
            "full_name": "New Analyst",
            "password": "InitialPassword123!",
        },
    )
    assert accepted.status_code == 201, accepted.text
    assert accepted.json()["user"]["role"] == "analyst"

    # Reusing same invite token fails
    reused = await client.post(
        "/api/v1/auth/accept-invite",
        json={"token": invite_token, "full_name": "Dup", "password": "InitialPassword123!"},
    )
    assert reused.status_code == 400

    # Forgot password + reset password
    clear_test_outbox()
    forgot = await client.post(
        "/api/v1/auth/forgot-password",
        json={"org_slug": "inv-org", "email": "newbie@inv.io"},
    )
    assert forgot.status_code == 200
    reset_mail = get_test_outbox()
    assert len(reset_mail) == 1
    reset_match = re.search(r"reset=([A-Za-z0-9_-]+)", reset_mail[0].text_body)
    assert reset_match is not None
    reset_token = reset_match.group(1)

    reset_res = await client.post(
        "/api/v1/auth/reset-password",
        json={"token": reset_token, "new_password": "UpdatedPassword456!"},
    )
    assert reset_res.status_code == 200

    # Old password fails, new password succeeds
    old_login = await client.post(
        "/api/v1/auth/login",
        json={"org_slug": "inv-org", "email": "newbie@inv.io", "password": "InitialPassword123!"},
    )
    assert old_login.status_code == 401
    new_login = await client.post(
        "/api/v1/auth/login",
        json={"org_slug": "inv-org", "email": "newbie@inv.io", "password": "UpdatedPassword456!"},
    )
    assert new_login.status_code == 200


async def test_google_oauth_url_and_callback_flow(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GOOGLE_OAUTH_CLIENT_ID", "test-google-client-id")
    monkeypatch.setenv("GOOGLE_OAUTH_CLIENT_SECRET", "test-google-secret")
    get_settings.cache_clear()

    await client.post(
        "/api/v1/auth/register",
        json={
            "org_name": "OAuth Org",
            "org_slug": "oauth-org",
            "full_name": "Admin",
            "email": "admin@oauth.io",
            "password": "StrongPass123!",
        },
    )

    url_res = await client.get("/api/v1/auth/oauth/google/url?org_slug=oauth-org")
    assert url_res.status_code == 200
    body = url_res.json()
    assert body["configured"] is True
    state_match = re.search(r"state=([^&]+)", body["url"])
    assert state_match is not None
    state = state_match.group(1)

    # Reject bad state
    bad = await client.post(
        "/api/v1/auth/oauth/google/callback",
        json={"code": "fake-code", "state": "invalid.state.token"},
    )
    assert bad.status_code == 400

    # Mock Google OAuth token + userinfo HTTP responses without touching FastAPI test client
    fake_oauth_client = AsyncMock()
    fake_oauth_client.__aenter__.return_value = fake_oauth_client
    fake_oauth_client.post.return_value = httpx.Response(200, json={"access_token": "google-tok"})
    fake_oauth_client.get.return_value = httpx.Response(
        200,
        json={"email": "sso.user@oauth.io", "email_verified": True, "name": "SSO User"},
    )
    with patch("app.services.auth_service._oauth_http_client", return_value=fake_oauth_client):
        cb = await client.post(
            "/api/v1/auth/oauth/google/callback",
            json={"code": "auth-code-123", "state": state},
        )
    assert cb.status_code == 200, cb.text
    assert cb.json()["user"]["email"] == "sso.user@oauth.io"
    assert cb.json()["user"]["role"] == "employee"


async def test_org_default_top_k_and_provider_selection(
    client: AsyncClient,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LOCAL_STORAGE_PATH", str(tmp_path))
    get_settings.cache_clear()

    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "org_name": "Prefs Org",
            "org_slug": "prefs-org",
            "full_name": "Admin",
            "email": "admin@prefs.io",
            "password": "StrongPass123!",
        },
    )
    token = reg.json()["access_token"]
    col_id = (await client.get("/api/v1/collections", headers=_auth(token))).json()[0]["id"]

    for i in range(4):
        await client.post(
            "/api/v1/documents/upload",
            headers=_auth(token),
            data={"collection_id": col_id, "title": f"Doc {i}"},
            files={"file": (f"d{i}.txt", f"Company policy document {i} details.".encode(), "text/plain")},
        )

    # Set org default_top_k=2
    patch_res = await client.patch(
        "/api/v1/org/integrations",
        headers=_auth(token),
        json={"default_top_k": 2},
    )
    assert patch_res.status_code == 200

    search_res = await client.post(
        "/api/v1/knowledge/search",
        headers=_auth(token),
        json={"query": "Company policy document"},
    )
    assert search_res.status_code == 200
    assert len(search_res.json()["results"]) == 2

    # Overview status check
    ov = await client.get("/api/v1/platform/overview")
    assert ov.status_code == 200
    assert all(m["status"] == "active" for m in ov.json()["modules"])

    # Provider auto-detection for Gemini & local cross-encoder
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("LLM_PROVIDER", "auto")
    monkeypatch.setenv("EMBEDDING_PROVIDER", "auto")
    monkeypatch.setenv("RERANKER_PROVIDER", "local_cross_encoder")
    monkeypatch.setenv("GEMINI_API_KEY", "dummy-gemini-key")
    get_settings.cache_clear()
    assert isinstance(get_llm_provider(), GeminiLLMProvider)
    assert isinstance(get_embedding_provider(), GeminiEmbeddingProvider)
    assert isinstance(get_reranker_provider(), LocalCrossEncoderReranker)
