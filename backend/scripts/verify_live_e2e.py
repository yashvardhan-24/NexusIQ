"""Live end-to-end smoke verification against a booted uvicorn FastAPI server."""

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
from alembic.config import Config

from alembic import command


def wait_for_ready(base_url: str, proc: subprocess.Popen[bytes], timeout_s: float = 45.0) -> None:
    deadline = time.monotonic() + timeout_s
    last_err = ""
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            output = proc.stdout.read().decode("utf-8", errors="replace") if proc.stdout else ""
            raise RuntimeError(f"Uvicorn exited early ({proc.returncode}):\n{output}")
        try:
            res = httpx.get(f"{base_url}/api/v1/readyz", timeout=2.0, trust_env=False)
            if res.status_code == 200 and res.json().get("status") == "ready":
                return
            last_err = f"status={res.status_code} body={res.text}"
        except httpx.HTTPError as exc:
            last_err = repr(exc)
        time.sleep(0.5)
    proc.terminate()
    output = proc.stdout.read().decode("utf-8", errors="replace") if proc.stdout else ""
    raise RuntimeError(
        f"Backend server did not become ready within {timeout_s}s (last_err={last_err}):\n{output}"
    )


def main() -> None:
    backend_dir = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        tmp_path = Path(tmp)
        db_url = f"sqlite+aiosqlite:///{(tmp_path / 'live_e2e.db').as_posix()}"
        storage_dir = str(tmp_path / "storage")

        alembic_cfg = Config(str(backend_dir / "alembic.ini"))
        alembic_cfg.set_main_option("script_location", str(backend_dir / "alembic"))
        alembic_cfg.set_main_option("sqlalchemy.url", db_url)
        command.upgrade(alembic_cfg, "head")

        env = os.environ.copy()
        env["DATABASE_URL"] = db_url
        env["LOCAL_STORAGE_PATH"] = storage_dir
        env["APP_ENV"] = "development"
        env["EMBEDDING_PROVIDER"] = "mock"
        env["LLM_PROVIDER"] = "mock"
        env["INGESTION_MODE"] = "inline"

        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "app.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                "18000",
            ],
            cwd=str(backend_dir),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )

        base_url = "http://127.0.0.1:18000"
        try:
            wait_for_ready(base_url, proc)

            with httpx.Client(base_url=base_url, timeout=15.0, trust_env=False) as client:
                reg = client.post(
                    "/api/v1/auth/register",
                    json={
                        "org_name": "Live Verify Corp",
                        "org_slug": "live-verify",
                        "full_name": "Live Admin",
                        "email": "admin@live.io",
                        "password": "StrongPassword123!",
                    },
                )
                assert reg.status_code == 201, reg.text
                token = reg.json()["access_token"]
                headers = {"Authorization": f"Bearer {token}"}

                cols = client.get("/api/v1/collections", headers=headers)
                assert cols.status_code == 200
                col_id = cols.json()[0]["id"]

                up = client.post(
                    "/api/v1/documents/upload",
                    headers=headers,
                    data={"collection_id": col_id, "title": "Live HR Handbook"},
                    files={
                        "file": (
                            "hr.md",
                            b"# Leave Policy\nEmployees completing two years receive 22 days paid leave.",
                            "text/markdown",
                        )
                    },
                )
                assert up.status_code == 201, up.text
                assert up.json()["status"] == "indexed"

                ask = client.post(
                    "/api/v1/knowledge/ask",
                    headers=headers,
                    json={"query": "What is the leave policy after two years?"},
                )
                assert ask.status_code == 200, ask.text
                assert len(ask.json()["citations"]) == 1

                res_job = client.post(
                    "/api/v1/research/jobs",
                    headers=headers,
                    json={"query": "Analyze employee leave entitlements after two years"},
                )
                assert res_job.status_code == 201, res_job.text
                assert res_job.json()["status"] == "completed"

                ag = client.post(
                    "/api/v1/agents",
                    headers=headers,
                    json={
                        "name": "Live Audit Agent",
                        "allowed_tools": [
                            "knowledge_search",
                            "structured_extract",
                            "citation_verify",
                        ],
                    },
                )
                assert ag.status_code == 201, ag.text
                run = client.post(
                    f"/api/v1/agents/{ag.json()['id']}/run",
                    headers=headers,
                    json={"input_text": "Extract leave days after two years"},
                )
                assert run.status_code == 201, run.text
                assert run.json()["status"] == "completed"

                analytics = client.get("/api/v1/org/analytics", headers=headers)
                assert analytics.status_code == 200
                data = analytics.json()
                assert data["indexed_documents"] == 1
                assert data["completed_research_jobs"] == 1
                assert data["total_agent_runs"] == 1

            print("LIVE_E2E_VERIFICATION_PASSED")
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()


if __name__ == "__main__":
    main()
