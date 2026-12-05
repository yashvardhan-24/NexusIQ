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


async def test_agent_create_run_traces_and_validation(
    client: AsyncClient,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LOCAL_STORAGE_PATH", str(tmp_path))
    get_settings.cache_clear()

    try:
        admin_token, col_id = await _bootstrap(client, "ag-org", "admin@ag.io")

        await client.post(
            "/api/v1/documents/upload",
            headers=_auth(admin_token),
            data={"collection_id": col_id, "title": "HR SLA Policy"},
            files={
                "file": (
                    "sla.txt",
                    b"Employees with 24 months tenure receive 22 days leave and 100 percent coverage.",
                    "text/plain",
                )
            },
        )

        tools_res = await client.get("/api/v1/agents/tools", headers=_auth(admin_token))
        assert tools_res.status_code == 200
        assert {t["name"] for t in tools_res.json()} >= {
            "knowledge_search",
            "structured_extract",
            "citation_verify",
        }

        # Unknown tool rejected
        bad_agent = await client.post(
            "/api/v1/agents",
            headers=_auth(admin_token),
            json={"name": "Bad Agent", "allowed_tools": ["shell_exec"]},
        )
        assert bad_agent.status_code == 422

        # Create valid agent
        ag_res = await client.post(
            "/api/v1/agents",
            headers=_auth(admin_token),
            json={
                "name": "Compliance Auditor Agent",
                "role": "Extracts tenure metrics and verifies citations",
                "allowed_tools": [
                    "knowledge_search",
                    "structured_extract",
                    "citation_verify",
                ],
                "allowed_collection_ids": [col_id],
            },
        )
        assert ag_res.status_code == 201, ag_res.text
        agent_id = ag_res.json()["id"]

        # Execute agent
        run_res = await client.post(
            f"/api/v1/agents/{agent_id}/run",
            headers=_auth(admin_token),
            json={"input_text": "What leave tenure metrics apply after 24 months?"},
        )
        assert run_res.status_code == 201, run_res.text
        run = run_res.json()
        assert run["status"] == "completed"
        assert len(run["trace_steps"]) == 5
        assert len(run["citations"]) == 1
        assert "22 days" in run["output_text"]

        runs_res = await client.get(
            f"/api/v1/agents/{agent_id}/runs",
            headers=_auth(admin_token),
        )
        assert runs_res.status_code == 200
        assert len(runs_res.json()) == 1
    finally:
        get_settings.cache_clear()


async def test_agent_rbac_acl_non_escalation_and_tenant_isolation(
    client: AsyncClient,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LOCAL_STORAGE_PATH", str(tmp_path))
    get_settings.cache_clear()

    try:
        token_a, _ = await _bootstrap(client, "ag-a", "admin@aga.io")
        token_b, _ = await _bootstrap(client, "ag-b", "admin@agb.io")

        # Provision employee & analyst
        for email, role in [("emp@aga.io", "employee"), ("analyst@aga.io", "analyst")]:
            await client.post(
                "/api/v1/org/members",
                headers=_auth(token_a),
                json={
                    "email": email,
                    "full_name": role,
                    "password": "Password123!",
                    "role": role,
                },
            )

        emp_token = (
            await client.post(
                "/api/v1/auth/login",
                json={"org_slug": "ag-a", "email": "emp@aga.io", "password": "Password123!"},
            )
        ).json()["access_token"]
        analyst_token = (
            await client.post(
                "/api/v1/auth/login",
                json={"org_slug": "ag-a", "email": "analyst@aga.io", "password": "Password123!"},
            )
        ).json()["access_token"]

        # Employee blocked from creating agents
        assert (
            await client.post(
                "/api/v1/agents",
                headers=_auth(emp_token),
                json={"name": "Nope"},
            )
        ).status_code == 403

        # Admin creates restricted collection + doc, and binds an agent to that restricted collection
        restricted = await client.post(
            "/api/v1/collections",
            headers=_auth(token_a),
            json={"name": "Board Secrets", "visibility": "restricted"},
        )
        restricted_id = restricted.json()["id"]
        await client.post(
            "/api/v1/documents/upload",
            headers=_auth(token_a),
            data={"collection_id": restricted_id, "title": "Board Secret Doc"},
            files={"file": ("secret.txt", b"Secret acquisition target is AcmeOne.", "text/plain")},
        )

        ag_res = await client.post(
            "/api/v1/agents",
            headers=_auth(token_a),
            json={
                "name": "Board Agent",
                "allowed_tools": ["knowledge_search", "citation_verify"],
                "allowed_collection_ids": [restricted_id],
            },
        )
        agent_id = ag_res.json()["id"]

        # Employee cannot run agent (403)
        assert (
            await client.post(
                f"/api/v1/agents/{agent_id}/run",
                headers=_auth(emp_token),
                json={"input_text": "acquisition target"},
            )
        ).status_code == 403

        # Analyst without restricted collection ACL cannot escalate privileges via agent
        run_res = await client.post(
            f"/api/v1/agents/{agent_id}/run",
            headers=_auth(analyst_token),
            json={"input_text": "What is the acquisition target?"},
        )
        assert run_res.status_code == 201
        assert run_res.json()["citations"] == []
        assert "AcmeOne" not in run_res.json()["output_text"]

        # Cross-tenant Org B cannot view or run Org A agent
        assert (
            await client.get(f"/api/v1/agents/{agent_id}/runs", headers=_auth(token_b))
        ).status_code == 404
        assert (
            await client.post(
                f"/api/v1/agents/{agent_id}/run",
                headers=_auth(token_b),
                json={"input_text": "test"},
            )
        ).status_code == 404
    finally:
        get_settings.cache_clear()
