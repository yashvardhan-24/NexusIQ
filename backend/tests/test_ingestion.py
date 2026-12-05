import io
from pathlib import Path

import pytest
from docx import Document as DocxDocument
from httpx import AsyncClient

from app.core.config import get_settings


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _setup_org(client: AsyncClient, slug: str, email: str) -> tuple[str, str]:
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

    cols = await client.get("/api/v1/collections", headers=_auth_header(token))
    assert cols.status_code == 200
    default_col_id = cols.json()[0]["id"]
    return token, default_col_id


def _build_docx_bytes() -> bytes:
    doc = DocxDocument()
    doc.add_heading("Leave Policy", level=1)
    doc.add_paragraph(
        "Employees with twenty-four months of continuous service receive 22 days of annual leave."
    )
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


async def test_upload_markdown_and_docx_ingestion(
    client: AsyncClient,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LOCAL_STORAGE_PATH", str(tmp_path))
    get_settings.cache_clear()

    try:
        token, col_id = await _setup_org(client, "ingest-a", "admin@ingesta.io")

        md_bytes = (
            b"# HR Handbook\n\n"
            b"## Two-Year Tenure Leave\n"
            b"Full-time staff completing two years earn 22 days paid leave and 5 recharge days.\n"
        )
        md_res = await client.post(
            "/api/v1/documents/upload",
            headers=_auth_header(token),
            data={"collection_id": col_id, "title": "HR Handbook 2026"},
            files={"file": ("handbook.md", md_bytes, "text/markdown")},
        )
        assert md_res.status_code == 201, md_res.text
        md_doc = md_res.json()
        assert md_doc["status"] == "indexed"
        assert md_doc["chunk_count"] >= 1
        assert md_doc["page_count"] == 1

        detail = await client.get(
            f"/api/v1/documents/{md_doc['id']}",
            headers=_auth_header(token),
        )
        assert detail.status_code == 200
        chunks = detail.json()["chunks"]
        assert len(chunks) == md_doc["chunk_count"]
        assert chunks[0]["section_title"] == "Two-Year Tenure Leave"
        assert "22 days paid leave" in chunks[0]["content"]

        docx_res = await client.post(
            "/api/v1/documents/upload",
            headers=_auth_header(token),
            data={"collection_id": col_id},
            files={
                "file": (
                    "leave.docx",
                    _build_docx_bytes(),
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
            },
        )
        assert docx_res.status_code == 201
        assert docx_res.json()["status"] == "indexed"

        # Unsupported file type rejected
        bad_res = await client.post(
            "/api/v1/documents/upload",
            headers=_auth_header(token),
            data={"collection_id": col_id},
            files={"file": ("malware.exe", b"MZ", "application/octet-stream")},
        )
        assert bad_res.status_code == 400

        # Delete document removes record
        del_res = await client.delete(
            f"/api/v1/documents/{md_doc['id']}",
            headers=_auth_header(token),
        )
        assert del_res.status_code == 204
        assert (
            await client.get(f"/api/v1/documents/{md_doc['id']}", headers=_auth_header(token))
        ).status_code == 404
    finally:
        get_settings.cache_clear()


async def test_document_acl_and_cross_tenant_isolation(
    client: AsyncClient,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LOCAL_STORAGE_PATH", str(tmp_path))
    get_settings.cache_clear()

    try:
        token_a, _ = await _setup_org(client, "tenant-a", "admin@tenanta.io")
        token_b, _ = await _setup_org(client, "tenant-b", "admin@tenantb.io")

        # Create restricted collection & employee in Tenant A
        restricted = await client.post(
            "/api/v1/collections",
            headers=_auth_header(token_a),
            json={"name": "Board Finance", "visibility": "restricted"},
        )
        restricted_id = restricted.json()["id"]

        emp_res = await client.post(
            "/api/v1/org/members",
            headers=_auth_header(token_a),
            json={
                "email": "emp@tenanta.io",
                "full_name": "Emp A",
                "password": "Password123!",
                "role": "employee",
            },
        )
        emp_id = emp_res.json()["id"]
        emp_login = await client.post(
            "/api/v1/auth/login",
            json={"org_slug": "tenant-a", "email": "emp@tenanta.io", "password": "Password123!"},
        )
        emp_token = emp_login.json()["access_token"]

        # Employee cannot upload to restricted collection
        denied_upload = await client.post(
            "/api/v1/documents/upload",
            headers=_auth_header(emp_token),
            data={"collection_id": restricted_id},
            files={"file": ("secret.txt", b"Q4 revenue forecast", "text/plain")},
        )
        assert denied_upload.status_code == 403

        # Admin uploads confidential document
        up = await client.post(
            "/api/v1/documents/upload",
            headers=_auth_header(token_a),
            data={"collection_id": restricted_id},
            files={"file": ("board.txt", b"Confidential board resolution", "text/plain")},
        )
        assert up.status_code == 201
        doc_id = up.json()["id"]

        # Employee cannot list or read restricted document; Tenant B cannot see it either
        assert (await client.get("/api/v1/documents", headers=_auth_header(emp_token))).json() == []
        assert (
            await client.get(f"/api/v1/documents/{doc_id}", headers=_auth_header(emp_token))
        ).status_code == 404
        assert (
            await client.get(f"/api/v1/documents/{doc_id}", headers=_auth_header(token_b))
        ).status_code == 404
        assert (
            await client.delete(f"/api/v1/documents/{doc_id}", headers=_auth_header(token_b))
        ).status_code == 404

        # Grant employee read ACL -> now visible
        await client.post(
            f"/api/v1/collections/{restricted_id}/permissions",
            headers=_auth_header(token_a),
            json={"user_id": emp_id, "access_level": "read"},
        )
        emp_docs = (await client.get("/api/v1/documents", headers=_auth_header(emp_token))).json()
        assert len(emp_docs) == 1
        assert emp_docs[0]["id"] == doc_id
    finally:
        get_settings.cache_clear()
