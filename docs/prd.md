# Product Requirements Document (PRD)

**Product**: Enterprise Knowledge & Research Intelligence Platform  
**Status**: Approved (M1)  
**Last Updated**: 2026-12-06

---

## 1. Problem Statement

Organizations with 10,000+ internal documents (HR policies, financial reports, technical architecture docs, legal contracts, research papers, SOPs) face three major challenges:
1. **Keyword Search Limitations**: Employees miss critical answers when terminology differs from their query.
2. **Access Control & Compliance Risks**: Standard AI chatbots often ignore document permissions or filter after retrieval, creating data leakage risks.
3. **No Verifiable Synthesis**: Generic assistants hallucinate without page-level citations and cannot execute multi-step cross-document research workflows.

## 2. Target Audience & Roles

| Role | Code | Capabilities |
| :--- | :--- | :--- |
| Organization Admin | `org_admin` | Manage org settings, users, roles, collections, integrations, audit logs, usage analytics. |
| Knowledge Manager | `knowledge_manager` | Upload/manage documents, collections, metadata tags, collection ACLs, re-indexing. |
| Research Analyst / Builder | `analyst` | Employee capabilities + run Research AI jobs, create/run agents in Agent Studio, export reports. |
| Standard Employee | `employee` | Search authorized collections, ask Knowledge AI questions, inspect citations, view own history. |
| Compliance Auditor | `auditor` | Read-only access to audit logs, query/citation trails, and permission history. |

## 3. Core Modules & Requirements

### 3.1 Knowledge AI
- Upload & ingest PDF, DOCX, Markdown, TXT, and CSV files into collections.
- Enforce collection-level and role-based access control at query time in PostgreSQL before any chunk reaches the LLM.
- Hybrid search (`pgvector` semantic + PostgreSQL full-text search) + dedicated reranking step.
- Streaming conversational Q&A with inline citations (`document_id`, `title`, `page_number`, `chunk_id`, `excerpt`, `score`) and multi-turn memory.

### 3.2 Research AI
- Multi-step LangGraph workflow: Query Decomposition -> Parallel Evidence Gathering -> Gap/Conflict Analysis -> Report Synthesis.
- Async execution via Celery + Redis with live progress tracking and Markdown/JSON report export.

### 3.3 Agent Studio
- Declarative agent configuration: prompt, allowed collections, tool allowlist, model profile.
- Sandboxed tool registry (`knowledge_search`, `document_summarize`, `research_subtask`, `structured_extract`, allowlisted HTTP webhooks).
- Execution history with step-by-step traces, latency, and token accounting.

### 3.4 Admin & Organization
- Multi-tenant organization isolation (`org_id`).
- User & RBAC management, collection permissions, append-only audit logs, usage analytics, and provider/connector settings.

## 4. Non-Functional Requirements
- **Tenant & RBAC Isolation**: `org_id` + permitted `collection_id` predicates enforced in every DB/vector query.
- **Security**: Argon2id password hashing, JWT access/refresh tokens, strict Pydantic v2 validation, MIME/size upload checks.
- **Reliability**: Idempotent background tasks with retry policies and persisted failure diagnostics.
- **Observability**: Structured JSON logs with correlation IDs, `/healthz`, and `/readyz`.
