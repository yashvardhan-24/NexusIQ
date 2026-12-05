from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_healthz_returns_ok() -> None:
    response = client.get("/api/v1/healthz")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert "X-Request-ID" in response.headers


def test_readyz_returns_ready() -> None:
    response = client.get("/api/v1/readyz")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ready"
    assert payload["checks"]["api"] == "ok"


def test_platform_overview_lists_four_modules() -> None:
    response = client.get("/api/v1/platform/overview")
    assert response.status_code == 200
    payload = response.json()
    module_ids = [module["id"] for module in payload["modules"]]
    assert module_ids == ["knowledge-ai", "research-ai", "agent-studio", "admin-org"]
