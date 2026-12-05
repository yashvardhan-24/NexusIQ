from httpx import AsyncClient


async def _register_org(
    client: AsyncClient,
    *,
    org_name: str,
    org_slug: str,
    email: str,
    password: str = "StrongPass123!",
) -> dict[str, object]:
    res = await client.post(
        "/api/v1/auth/register",
        json={
            "org_name": org_name,
            "org_slug": org_slug,
            "full_name": f"Admin {org_slug}",
            "email": email,
            "password": password,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def test_register_login_and_refresh_flow(client: AsyncClient) -> None:
    reg = await _register_org(
        client,
        org_name="Acme Corp",
        org_slug="acme",
        email="admin@acme.io",
    )
    assert reg["user"]["role"] == "org_admin"
    assert reg["organization"]["slug"] == "acme"

    # Duplicate org slug rejected
    dup = await client.post(
        "/api/v1/auth/register",
        json={
            "org_name": "Acme Two",
            "org_slug": "acme",
            "full_name": "Other",
            "email": "other@acme.io",
            "password": "StrongPass123!",
        },
    )
    assert dup.status_code == 409

    # Wrong password rejected
    bad_login = await client.post(
        "/api/v1/auth/login",
        json={"org_slug": "acme", "email": "admin@acme.io", "password": "wrong"},
    )
    assert bad_login.status_code == 401

    # Valid login + refresh + /me
    login = await client.post(
        "/api/v1/auth/login",
        json={"org_slug": "acme", "email": "admin@acme.io", "password": "StrongPass123!"},
    )
    assert login.status_code == 200
    tokens = login.json()

    me = await client.get("/api/v1/auth/me", headers=_auth_header(tokens["access_token"]))
    assert me.status_code == 200
    assert me.json()["email"] == "admin@acme.io"

    refreshed = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert refreshed.status_code == 200
    assert refreshed.json()["access_token"]


async def test_rbac_and_inactive_user_enforcement(client: AsyncClient) -> None:
    reg = await _register_org(client, org_name="Beta", org_slug="beta", email="admin@beta.io")
    admin_token = str(reg["access_token"])

    # Provision employee and auditor
    emp_res = await client.post(
        "/api/v1/org/members",
        headers=_auth_header(admin_token),
        json={
            "email": "emp@beta.io",
            "full_name": "Emp One",
            "password": "EmployeePass123!",
            "role": "employee",
        },
    )
    assert emp_res.status_code == 201
    emp_id = emp_res.json()["id"]

    aud_res = await client.post(
        "/api/v1/org/members",
        headers=_auth_header(admin_token),
        json={
            "email": "aud@beta.io",
            "full_name": "Auditor One",
            "password": "AuditorPass123!",
            "role": "auditor",
        },
    )
    assert aud_res.status_code == 201

    emp_login = await client.post(
        "/api/v1/auth/login",
        json={"org_slug": "beta", "email": "emp@beta.io", "password": "EmployeePass123!"},
    )
    emp_token = emp_login.json()["access_token"]

    aud_login = await client.post(
        "/api/v1/auth/login",
        json={"org_slug": "beta", "email": "aud@beta.io", "password": "AuditorPass123!"},
    )
    aud_token = aud_login.json()["access_token"]

    # Employee blocked from admin routes and collection creation
    assert (await client.get("/api/v1/org/members", headers=_auth_header(emp_token))).status_code == 403
    assert (await client.get("/api/v1/org/audit-logs", headers=_auth_header(emp_token))).status_code == 403
    assert (
        await client.post(
            "/api/v1/collections",
            headers=_auth_header(emp_token),
            json={"name": "Unauthorized", "visibility": "org_wide"},
        )
    ).status_code == 403

    # Auditor can read members and audit logs, but cannot create members
    assert (await client.get("/api/v1/org/members", headers=_auth_header(aud_token))).status_code == 200
    audit_res = await client.get("/api/v1/org/audit-logs", headers=_auth_header(aud_token))
    assert audit_res.status_code == 200
    assert len(audit_res.json()) >= 3

    assert (
        await client.post(
            "/api/v1/org/members",
            headers=_auth_header(aud_token),
            json={
                "email": "x@beta.io",
                "full_name": "X",
                "password": "Password123!",
                "role": "employee",
            },
        )
    ).status_code == 403

    # Deactivating employee blocks future login and existing token
    deact = await client.patch(
        f"/api/v1/org/members/{emp_id}",
        headers=_auth_header(admin_token),
        json={"is_active": False},
    )
    assert deact.status_code == 200
    assert (await client.get("/api/v1/auth/me", headers=_auth_header(emp_token))).status_code == 401
    assert (
        await client.post(
            "/api/v1/auth/login",
            json={"org_slug": "beta", "email": "emp@beta.io", "password": "EmployeePass123!"},
        )
    ).status_code == 403


async def test_cross_tenant_isolation_and_collection_acls(client: AsyncClient) -> None:
    org_a = await _register_org(client, org_name="Org A", org_slug="org-a", email="a@orga.io")
    org_b = await _register_org(client, org_name="Org B", org_slug="org-b", email="b@orgb.io")
    token_a = str(org_a["access_token"])
    token_b = str(org_b["access_token"])

    # Create employee in Org A
    emp_a = await client.post(
        "/api/v1/org/members",
        headers=_auth_header(token_a),
        json={
            "email": "emp@orga.io",
            "full_name": "Org A Employee",
            "password": "Password123!",
            "role": "employee",
        },
    )
    assert emp_a.status_code == 201
    emp_a_id = emp_a.json()["id"]

    emp_a_login = await client.post(
        "/api/v1/auth/login",
        json={"org_slug": "org-a", "email": "emp@orga.io", "password": "Password123!"},
    )
    emp_a_token = emp_a_login.json()["access_token"]

    # Org A admin creates a restricted collection
    restricted = await client.post(
        "/api/v1/collections",
        headers=_auth_header(token_a),
        json={
            "name": "Executive Board Docs",
            "description": "Confidential",
            "visibility": "restricted",
        },
    )
    assert restricted.status_code == 201
    restricted_id = restricted.json()["id"]

    # Org B admin cannot see or modify Org A's member or collection
    b_members = await client.get("/api/v1/org/members", headers=_auth_header(token_b))
    assert b_members.status_code == 200
    assert all(m["email"] != "emp@orga.io" for m in b_members.json())

    assert (
        await client.patch(
            f"/api/v1/org/members/{emp_a_id}",
            headers=_auth_header(token_b),
            json={"role": "org_admin"},
        )
    ).status_code == 404

    assert (
        await client.get(
            f"/api/v1/collections/{restricted_id}/permissions",
            headers=_auth_header(token_b),
        )
    ).status_code == 404

    # Employee in Org A only sees default org_wide collection, NOT restricted collection
    emp_cols_before = await client.get("/api/v1/collections", headers=_auth_header(emp_a_token))
    assert emp_cols_before.status_code == 200
    names_before = [c["name"] for c in emp_cols_before.json()]
    assert "General Knowledge" in names_before
    assert "Executive Board Docs" not in names_before

    # Grant explicit user ACL to emp_a
    grant = await client.post(
        f"/api/v1/collections/{restricted_id}/permissions",
        headers=_auth_header(token_a),
        json={"user_id": emp_a_id, "access_level": "read"},
    )
    assert grant.status_code == 201
    perm_id = grant.json()["id"]

    emp_cols_after = await client.get("/api/v1/collections", headers=_auth_header(emp_a_token))
    names_after = [c["name"] for c in emp_cols_after.json()]
    assert "Executive Board Docs" in names_after

    # Revoke permission -> restricted collection disappears again
    revoke = await client.delete(
        f"/api/v1/collections/{restricted_id}/permissions/{perm_id}",
        headers=_auth_header(token_a),
    )
    assert revoke.status_code == 204

    emp_cols_revoked = await client.get("/api/v1/collections", headers=_auth_header(emp_a_token))
    names_revoked = [c["name"] for c in emp_cols_revoked.json()]
    assert "Executive Board Docs" not in names_revoked
