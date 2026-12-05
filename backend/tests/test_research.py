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


async def test_research_graph_synthesis_conflicts_and_export(
    client: AsyncClient,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LOCAL_STORAGE_PATH", str(tmp_path))
    get_settings.cache_clear()

    try:
        admin_token, col_id = await _bootstrap(client, "res-org", "admin@res.io")

        # Provision analyst & employee
        await client.post(
            "/api/v1/org/members",
            headers=_auth(admin_token),
            json={
                "email": "analyst@res.io",
                "full_name": "Analyst",
                "password": "Password123!",
                "role": "analyst",
            },
        )
        await client.post(
            "/api/v1/org/members",
            headers=_auth(admin_token),
            json={
                "email": "emp@res.io",
                "full_name": "Employee",
                "password": "Password123!",
                "role": "employee",
            },
        )

        analyst_token = (
            await client.post(
                "/api/v1/auth/login",
                json={"org_slug": "res-org", "email": "analyst@res.io", "password": "Password123!"},
            )
        ).json()["access_token"]
        emp_token = (
            await client.post(
                "/api/v1/auth/login",
                json={"org_slug": "res-org", "email": "emp@res.io", "password": "Password123!"},
            )
        ).json()["access_token"]

        # Upload two contrasting compliance/engineering docs
        await client.post(
            "/api/v1/documents/upload",
            headers=_auth(admin_token),
            data={"collection_id": col_id, "title": "Security Key Rotation RFC"},
            files={
                "file": (
                    "rfc.txt",
                    b"Production clusters enforce mTLS and rotate encryption keys every 180 days.",
                    "text/plain",
                )
            },
        )
        await client.post(
            "/api/v1/documents/upload",
            headers=_auth(admin_token),
            data={"collection_id": col_id, "title": "Vendor DPA Compliance Clauses"},
            files={
                "file": (
                    "dpa.txt",
                    b"Vendor DPA requires encryption key rotation audit logs every 90 days.",
                    "text/plain",
                )
            },
        )

        # Employee blocked from creating research jobs
        denied = await client.post(
            "/api/v1/research/jobs",
            headers=_auth(emp_token),
            json={"query": "Compare encryption key rotation policies"},
        )
        assert denied.status_code == 403

        # Analyst launches research job
        job_res = await client.post(
            "/api/v1/research/jobs",
            headers=_auth(analyst_token),
            json={"query": "Compare encryption key rotation standards and vendor DPA obligations"},
        )
        assert job_res.status_code == 201, job_res.text
        job = job_res.json()
        assert job["status"] == "completed"
        assert job["progress"] == 100
        assert len(job["plan"]["sub_queries"]) >= 2
        assert len(job["findings"]) >= 2
        assert any("day" in c.lower() for c in job["conflicts"])
        assert "## References" in job["report_markdown"]

        # Export Markdown
        exp = await client.get(
            f"/api/v1/research/jobs/{job['id']}/export",
            headers=_auth(analyst_token),
        )
        assert exp.status_code == 200
        assert "text/markdown" in exp.headers["content-type"]
        assert "# Research Report:" in exp.text
    finally:
        get_settings.cache_clear()


async def test_research_respects_collection_acls_and_tenant_isolation(
    client: AsyncClient,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LOCAL_STORAGE_PATH", str(tmp_path))
    get_settings.cache_clear()

    try:
        token_a, _ = await _bootstrap(client, "res-a", "admin@resa.io")
        token_b, _ = await _bootstrap(client, "res-b", "admin@resb.io")

        await client.post(
            "/api/v1/org/members",
            headers=_auth(token_a),
            json={
                "email": "analyst@resa.io",
                "full_name": "Analyst A",
                "password": "Password123!",
                "role": "analyst",
            },
        )
        analyst_token = (
            await client.post(
                "/api/v1/auth/login",
                json={"org_slug": "res-a", "email": "analyst@resa.io", "password": "Password123!"},
            )
        ).json()["access_token"]

        # Secret restricted collection
        restricted = await client.post(
            "/api/v1/collections",
            headers=_auth(token_a),
            json={"name": "M&A Confidential", "visibility": "restricted"},
        )
        restricted_id = restricted.json()["id"]
        await client.post(
            "/api/v1/documents/upload",
            headers=_auth(token_a),
            data={"collection_id": restricted_id, "title": "Project Mercury Memo"},
            files={
                "file": (
                    "mercury.txt",
                    b"Project Mercury acquisition budget is 450 million dollars.",
                    "text/plain",
                )
            },
        )

        # Analyst cannot leak Project Mercury in research report
        job_res = await client.post(
            "/api/v1/research/jobs",
            headers=_auth(analyst_token),
            json={
                "query": "What is the Project Mercury acquisition budget?",
                "collection_ids": [restricted_id],
            },
        )
        assert job_res.status_code == 201
        job = job_res.json()
        assert job["citations"] == []
        assert "450 million" not in job["report_markdown"]

        # Cross-tenant Org B cannot view Org A job
        assert (
            await client.get(f"/api/v1/research/jobs/{job['id']}", headers=_auth(token_b))
        ).status_code == 404
    finally:
        get_settings.cache_clear()
