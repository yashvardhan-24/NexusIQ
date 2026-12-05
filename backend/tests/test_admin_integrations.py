from pathlib import Path

import pytest
from httpx import AsyncClient

from app.core.config import get_settings


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _bootstrap(client: AsyncClient, slug: str, email: str) -> tuple[str, str]:
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "org_name": f"Org {slug}",
            "org_slug": slug,
            "full_name": "Admin",
            "email": email,
            "password": "StrongPass123!",
        },
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    cols = await client.get("/api/v1/collections", headers=_auth(token))
    return token, cols.json()[0]["id"]


async def test_org_analytics_audit_filters_and_integrations(
    client: AsyncClient,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LOCAL_STORAGE_PATH", str(tmp_path))
    monkeypatch.setenv("OPENAI_API_KEY", "sk-super-secret-value")
    monkeypatch.setenv("EMBEDDING_PROVIDER", "mock")
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    get_settings.cache_clear()

    try:
        token_a, col_a = await _bootstrap(client, "adm-a", "admin@adma.io")
        token_b, col_b = await _bootstrap(client, "adm-b", "admin@admb.io")

        # Provision employee & auditor in Org A
        await client.post(
            "/api/v1/org/members",
            headers=_auth(token_a),
            json={
                "email": "emp@adma.io",
                "full_name": "Emp",
                "password": "Password123!",
                "role": "employee",
            },
        )
        await client.post(
            "/api/v1/org/members",
            headers=_auth(token_a),
            json={
                "email": "aud@adma.io",
                "full_name": "Aud",
                "password": "Password123!",
                "role": "auditor",
            },
        )
        emp_token = (
            await client.post(
                "/api/v1/auth/login",
                json={"org_slug": "adm-a", "email": "emp@adma.io", "password": "Password123!"},
            )
        ).json()["access_token"]
        aud_token = (
            await client.post(
                "/api/v1/auth/login",
                json={"org_slug": "adm-a", "email": "aud@adma.io", "password": "Password123!"},
            )
        ).json()["access_token"]

        # Create activity in Org A & separate document in Org B
        await client.post(
            "/api/v1/documents/upload",
            headers=_auth(token_a),
            data={"collection_id": col_a, "title": "Policy A"},
            files={"file": ("a.txt", b"Org A remote policy allows 3 days remote.", "text/plain")},
        )
        await client.post(
            "/api/v1/documents/upload",
            headers=_auth(token_b),
            data={"collection_id": col_b, "title": "Policy B"},
            files={"file": ("b.txt", b"Org B private document.", "text/plain")},
        )
        ag = await client.post(
            "/api/v1/agents",
            headers=_auth(token_a),
            json={"name": "Audit Agent"},
        )
        assert ag.status_code == 201

        # Analytics scoped strictly to Org A
        analytics_res = await client.get("/api/v1/org/analytics", headers=_auth(aud_token))
        assert analytics_res.status_code == 200
        analytics = analytics_res.json()
        assert analytics["total_members"] == 3
        assert analytics["total_documents"] == 1
        assert analytics["indexed_documents"] == 1
        assert analytics["total_agents"] == 1
        assert analytics["audit_events_count"] >= 4

        # Employee blocked from analytics and integrations
        assert (
            await client.get("/api/v1/org/analytics", headers=_auth(emp_token))
        ).status_code == 403
        assert (
            await client.get("/api/v1/org/integrations", headers=_auth(emp_token))
        ).status_code == 403

        # Audit log action filter
        filtered_logs = await client.get(
            "/api/v1/org/audit-logs?action=agent.",
            headers=_auth(aud_token),
        )
        assert filtered_logs.status_code == 200
        assert len(filtered_logs.json()) == 1
        assert filtered_logs.json()[0]["action"] == "agent.created"

        # Integrations read never leaks secret key
        integ_res = await client.get("/api/v1/org/integrations", headers=_auth(aud_token))
        assert integ_res.status_code == 200
        assert integ_res.json()["llm_api_key_configured"] is True
        assert "sk-super-secret-value" not in integ_res.text

        # Auditor blocked from modifying integrations; Admin allowed
        assert (
            await client.patch(
                "/api/v1/org/integrations",
                headers=_auth(aud_token),
                json={"default_top_k": 8},
            )
        ).status_code == 403

        patch_res = await client.patch(
            "/api/v1/org/integrations",
            headers=_auth(token_a),
            json={"default_top_k": 8, "strict_citation_mode": False, "retention_days": 180},
        )
        assert patch_res.status_code == 200
        updated = patch_res.json()
        assert updated["default_top_k"] == 8
        assert updated["strict_citation_mode"] is False
        assert updated["retention_days"] == 180
    finally:
        get_settings.cache_clear()
