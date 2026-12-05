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


async def test_rag_ask_citations_streaming_and_memory(
    client: AsyncClient,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LOCAL_STORAGE_PATH", str(tmp_path))
    get_settings.cache_clear()

    try:
        token, col_id = await _bootstrap(client, "rag-org", "admin@rag.io")
        hr_doc = (
            b"# Global Employee Handbook\n\n"
            b"## Tenure Leave Policy\n"
            b"Employees who have completed two years of continuous service receive "
            b"22 days of annual paid leave plus 5 recharge days per calendar year.\n"
        )
        up = await client.post(
            "/api/v1/documents/upload",
            headers=_auth(token),
            data={"collection_id": col_id, "title": "Global Employee Handbook 2026"},
            files={"file": ("handbook.md", hr_doc, "text/markdown")},
        )
        assert up.status_code == 201

        # Grounded Q&A
        ask1 = await client.post(
            "/api/v1/knowledge/ask",
            headers=_auth(token),
            json={
                "query": "What is our company's leave policy for employees who have completed two years?"
            },
        )
        assert ask1.status_code == 200, ask1.text
        data1 = ask1.json()
        assert data1["citations"], "Expected non-empty citations"
        cit = data1["citations"][0]
        assert cit["document_title"] == "Global Employee Handbook 2026"
        assert cit["section_title"] == "Tenure Leave Policy"
        assert cit["page_number"] == 1
        assert "22 days of annual paid leave" in cit["excerpt"]
        assert "[1]" in data1["message"]["content"]

        conv_id = data1["conversation_id"]

        # Multi-turn follow-up
        ask2 = await client.post(
            "/api/v1/knowledge/ask",
            headers=_auth(token),
            json={"query": "How many recharge days are included?", "conversation_id": conv_id},
        )
        assert ask2.status_code == 200
        assert ask2.json()["conversation_id"] == conv_id

        detail = await client.get(
            f"/api/v1/knowledge/conversations/{conv_id}",
            headers=_auth(token),
        )
        assert detail.status_code == 200
        assert len(detail.json()["messages"]) == 4

        # SSE streaming endpoint
        stream_res = await client.post(
            "/api/v1/knowledge/ask/stream",
            headers=_auth(token),
            json={"query": "Summarize the two-year leave policy."},
        )
        assert stream_res.status_code == 200
        body = stream_res.text
        assert "event: citations" in body
        assert "event: token" in body
        assert "event: done" in body
    finally:
        get_settings.cache_clear()


async def test_rag_enforces_pre_retrieval_acl_and_tenant_isolation(
    client: AsyncClient,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LOCAL_STORAGE_PATH", str(tmp_path))
    get_settings.cache_clear()

    try:
        token_a, _ = await _bootstrap(client, "sec-a", "admin@seca.io")
        token_b, _ = await _bootstrap(client, "sec-b", "admin@secb.io")

        # Create employee in Org A
        emp = await client.post(
            "/api/v1/org/members",
            headers=_auth(token_a),
            json={
                "email": "emp@seca.io",
                "full_name": "Emp",
                "password": "Password123!",
                "role": "employee",
            },
        )
        emp_id = emp.json()["id"]
        emp_token = (
            await client.post(
                "/api/v1/auth/login",
                json={"org_slug": "sec-a", "email": "emp@seca.io", "password": "Password123!"},
            )
        ).json()["access_token"]

        # Create restricted collection with secret compensation doc
        restricted = await client.post(
            "/api/v1/collections",
            headers=_auth(token_a),
            json={"name": "Exec Comp", "visibility": "restricted"},
        )
        restricted_id = restricted.json()["id"]

        await client.post(
            "/api/v1/documents/upload",
            headers=_auth(token_a),
            data={"collection_id": restricted_id, "title": "Exec Bonus Memo"},
            files={
                "file": (
                    "bonus.txt",
                    b"Executive Bonus Pool is 15 percent of EBITDA.",
                    "text/plain",
                )
            },
        )

        # Unauthorized employee gets 0 results even when explicitly targeting restricted_id
        unauth_search = await client.post(
            "/api/v1/knowledge/search",
            headers=_auth(emp_token),
            json={"query": "Executive Bonus Pool EBITDA", "collection_ids": [restricted_id]},
        )
        assert unauth_search.status_code == 200
        assert unauth_search.json()["results"] == []

        unauth_ask = await client.post(
            "/api/v1/knowledge/ask",
            headers=_auth(emp_token),
            json={"query": "What is the Executive Bonus Pool?"},
        )
        assert unauth_ask.status_code == 200
        assert unauth_ask.json()["citations"] == []
        assert "15 percent" not in unauth_ask.json()["message"]["content"]

        # Cross-tenant user in Org B cannot read Org A's conversation
        emp_conv_id = unauth_ask.json()["conversation_id"]
        assert (
            await client.get(
                f"/api/v1/knowledge/conversations/{emp_conv_id}",
                headers=_auth(token_b),
            )
        ).status_code == 404

        # Grant ACL -> now employee can retrieve and cite Exec Bonus Memo
        await client.post(
            f"/api/v1/collections/{restricted_id}/permissions",
            headers=_auth(token_a),
            json={"user_id": emp_id, "access_level": "read"},
        )
        auth_search = await client.post(
            "/api/v1/knowledge/search",
            headers=_auth(emp_token),
            json={"query": "Executive Bonus Pool EBITDA"},
        )
        assert auth_search.status_code == 200
        assert len(auth_search.json()["results"]) == 1
        assert "15 percent" in auth_search.json()["results"][0]["excerpt"]
    finally:
        get_settings.cache_clear()
