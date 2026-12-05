from httpx import AsyncClient


async def test_healthz_returns_ok(client: AsyncClient) -> None:
    response = await client.get("/api/v1/healthz")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert "X-Request-ID" in response.headers
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"


async def test_readyz_returns_ready(client: AsyncClient) -> None:
    response = await client.get("/api/v1/readyz")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ready"
    assert payload["checks"]["api"] == "ok"
    assert payload["checks"]["database"] == "ok"


async def test_platform_overview_lists_four_modules(client: AsyncClient) -> None:
    response = await client.get("/api/v1/platform/overview")
    assert response.status_code == 200
    payload = response.json()
    module_ids = [module["id"] for module in payload["modules"]]
    assert module_ids == ["knowledge-ai", "research-ai", "agent-studio", "admin-org"]
