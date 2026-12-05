# Enterprise Knowledge & Research Intelligence Platform

An enterprise-grade, multi-tenant AI knowledge and research platform built with **Next.js (TypeScript + Tailwind CSS + shadcn/ui)**, **FastAPI**, **PostgreSQL + pgvector**, **Celery + Redis**, **S3-compatible object storage**, and **LangChain / LangGraph**.

## Core Modules

1. **Knowledge AI** — Permission-scoped document ingestion, hybrid retrieval (`pgvector` + PostgreSQL FTS), reranking, conversational Q&A, and verifiable page-level citations.
2. **Research AI** — Multi-step LangGraph research planner, parallel evidence gatherer, conflict detection, and structured report generation.
3. **Agent Studio** — Configurable enterprise agents, sandboxed tool registry, workflow execution, and step-by-step trace monitoring.
4. **Admin & Organization** — Multi-tenant workspaces, RBAC & collection ACLs, immutable audit logs, usage analytics, and integrations.

## Repository Layout

```text
deployer/
├── frontend/                 # Next.js App Router + TypeScript + Tailwind + shadcn/ui
├── backend/                  # FastAPI + SQLAlchemy + Alembic + Celery + LangGraph
├── infra/                    # Docker Compose, Postgres init, env templates
├── docs/                     # PRD, Architecture, UI/UX Spec, ADRs
└── .github/workflows/        # CI pipeline
```

## Milestone Roadmap

- **M1**: Product requirements & architecture (`docs/`)
- **M2**: UI/UX design & complete application structure
- **M3**: Authentication, organizations & RBAC
- **M4**: Document ingestion pipeline
- **M5**: Hybrid RAG engine & Knowledge AI
- **M6**: Research AI
- **M7**: Agent Studio
- **M8**: Admin dashboard & integrations
- **M9**: Testing, security & optimization
- **M10**: Production deployment & verification
