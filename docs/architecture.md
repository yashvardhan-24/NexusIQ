# System Architecture & Tech Stack Specification

**Status**: Approved (M1)  
**Last Updated**: 2026-12-06

---

## 1. Standardized Technology Stack

| Layer | Technology | Purpose |
| :--- | :--- | :--- |
| Frontend | Next.js (App Router) + TypeScript | SSR/CSR web application |
| UI System | Tailwind CSS + shadcn/ui | Composable enterprise component library |
| Backend API | Python 3.11 + FastAPI | Async REST + SSE streaming API |
| Database & Vector | PostgreSQL + `pgvector` | Relational RBAC, metadata, FTS (`tsvector`), HNSW vectors |
| AI Orchestration | LangChain + LangGraph | Stateful RAG, Research AI graphs, Agent Studio execution |
| Providers | Abstraction interfaces | Pluggable OpenAI, Cohere, local, and mock test adapters |
| Background Jobs | Celery + Redis | Document ingestion, Research AI, async agent runs |
| Object Storage | S3-compatible (MinIO dev / S3 prod) | Raw document storage with tenant-prefixed keys |
| Containerization | Docker + Docker Compose | Reproducible local and production environments |

## 2. High-Level Architecture

```mermaid
flowchart TD
    User["Employees / Analysts / Admins"] --> Web["Next.js Web App"]
    Web -->|"REST + SSE + JWT"| API["FastAPI Backend"]

    subgraph Core["Backend Core & Security"]
        API --> Auth["Auth & RBAC / ACL Guard"]
        API --> PG[("PostgreSQL + pgvector + FTS")]
        API --> S3["S3-Compatible Object Storage"]
        API --> Redis["Redis Broker & Cache"]
    end

    Redis --> Worker["Celery Workers"]

    subgraph AI["AI Orchestration Layer"]
        Worker --> Ingest["Document Ingestion"]
        API --> RAG["RAG Retrieval + Rerank"]
        Worker --> Research["Research AI Graph"]
        Worker --> Agents["Agent Studio Runtime"]
    end

    Ingest --> PG
    Ingest --> S3
    RAG --> PG
    RAG --> Providers["LLM / Embedding / Reranker Providers"]
    Research --> RAG
    Research --> Providers
    Agents --> RAG
    Agents --> Providers
```

## 3. Security Invariant: Pre-Retrieval Authorization
All vector similarity searches and full-text queries execute inside PostgreSQL with explicit `org_id` and `collection_id = ANY(:permitted_collection_ids)` predicates. Unauthorized chunks are never retrieved, ranked, or passed to an LLM.

## 4. Provider Abstraction Contracts
- `LLMProvider`: `generate()`, `stream()`
- `EmbeddingProvider`: `embed_documents()`, `embed_query()`
- `RerankerProvider`: `rerank()`
- `StorageProvider`: `put_object()`, `get_object()`, `delete_object()`, `presign_url()`

## 5. Core Schema Overview
- `organizations`, `users`
- `collections`, `collection_permissions`
- `documents`, `document_chunks` (`embedding VECTOR(1536)`, `content_tsv TSVECTOR`)
- `conversations`, `messages` (`citations JSONB`)
- `research_jobs`
- `agents`, `agent_runs`
- `audit_logs`
