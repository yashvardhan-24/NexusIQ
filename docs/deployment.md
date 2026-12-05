# Production Deployment & Verification Guide (M10)

## 1. Prerequisites

- Docker Engine + Docker Compose v2 on target Linux host (or managed PostgreSQL 16 + `pgvector`, Redis 7, and S3 bucket).
- Domain DNS A/AAAA record pointing to the host (e.g., `app.yourdomain.com`).
- TLS certificate (`fullchain.pem` and `privkey.pem` via Let's Encrypt / Certbot or cloud load balancer).

## 2. Environment Configuration

1. Copy `.env.production.example` to `.env.production`:
   ```bash
   cp .env.production.example .env.production
   ```
2. Set strong unique values for `JWT_SECRET_KEY` (>= 32 chars, validated at startup), `POSTGRES_PASSWORD`, `CORS_ORIGINS`, `S3_*`, `OPENAI_API_KEY`, and `NEXT_PUBLIC_API_URL`.

## 3. Deploy with Docker Compose + Nginx TLS

```bash
docker compose --env-file .env.production -f infra/docker-compose.prod.yml up -d --build
```

What happens automatically on boot:
1. `postgres` initializes `vector` (`pgvector`) and `pgcrypto` extensions via `infra/postgres/init.sql`.
2. `backend` runs `alembic upgrade head` via `backend/scripts/entrypoint.sh` before starting `uvicorn` (2 workers, non-root `appuser`).
3. `worker` starts Celery workers listening on Redis for document ingestion and Research AI jobs.
4. `frontend` serves the standalone Next.js production bundle.
5. `nginx` terminates TLS 1.2/1.3, redirects HTTP -> HTTPS, disables buffering for Knowledge AI SSE streams, and routes `/api/` -> `backend:8000` and `/` -> `frontend:3000`.

## 4. Post-Deploy Verification Checklist

1. **Liveness & Readiness**:
   ```bash
   curl -fsS https://app.yourdomain.com/api/v1/healthz
   curl -fsS https://app.yourdomain.com/api/v1/readyz
   ```
2. **Workspace Bootstrap & Ingestion Smoke Test**:
   - Visit `https://app.yourdomain.com/login` -> register initial organization (`org_admin`).
   - Upload a test document on `/documents` and confirm status transitions to `indexed`.
   - Ask a question on `/knowledge` and verify inline citations `[1]` and Citation Inspector provenance.
   - Launch a Research AI job on `/research` and export Markdown.
   - Run an Agent on `/agents` and inspect execution traces.
   - Verify audit logs and analytics on `/admin`.
