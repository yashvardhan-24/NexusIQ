# UI/UX Design & Application Structure Specification (M2)

**Status**: Active (Milestone M2)  
**Last Updated**: 2026-12-06

---

## 1. Design Principles

1. **Verifiability First**: Every AI claim surfaces source provenance (document title, collection, page number, relevance score, and expandable excerpt) without leaving the reading flow.
2. **Permission Transparency**: Users always see which collections are in scope for a query or research job; restricted collections clearly display access badges.
3. **Progressive Disclosure**: Clean, uncluttered workspaces by default—citation drawers, execution traces, and pipeline logs expand on demand.
4. **Responsive Multi-Pane Architecture**: Works seamlessly on wide desktop monitors (3-pane intelligence layout) and compact viewports (collapsible drawers & stacked cards).

## 2. Visual System & Tokens

- **Typography**: `Inter` (UI & prose), `JetBrains Mono` (citations, IDs, JSON traces, code, latency metrics).
- **Theme**: Dark-first enterprise slate (`#090D16` canvas, `#111827` surface, `#1F2937` borders) with full Light Mode support (`#F8FAFC` canvas, `#FFFFFF` surface) via CSS variables.
- **Accents**:
  - Primary Intelligence Accent: Emerald (`#10B981`)
  - Agent / Workflow Accent: Sky/Cyan (`#0EA5E9`)
  - Status Semantics: Indexed/Success (`emerald`), Processing/Running (`amber`), Error/Denied (`rose`), Restricted (`violet`).

## 3. Information Architecture & Routes

| Route | Module | Primary Purpose |
| :--- | :--- | :--- |
| `/` | Command Overview | Quick Knowledge Ask bar, recent threads, active research jobs, knowledge base stats |
| `/knowledge` | 01. Knowledge AI | 3-pane conversational Q&A, collection scope selector, inline citations & source inspector |
| `/documents` | 01. Knowledge Base | Collection explorer, document upload, ingestion status pipeline, access policy badges |
| `/research` | 02. Research AI | Research brief launcher, multi-stage LangGraph progress tracker, structured report & references |
| `/agents` | 03. Agent Studio | Agent catalog, declarative step/tool builder, execution history & step trace inspector |
| `/admin` | 04. Admin & Org | Users & RBAC matrix, collection ACLs, audit log viewer, usage analytics, integrations |
| `/login` | Authentication | Organization workspace sign-in & session entry |

## 4. Core User Journeys

### Journey A: Employee Asking a Policy Question (Knowledge AI)
1. Employee lands on `/` or `/knowledge`, sees permitted collections automatically scoped.
2. Enters question (e.g., *"What is our leave policy after two years?"*).
3. Streams grounded response with numbered citation pills `[1]`, `[2]`.
4. Clicking `[1]` opens the right-hand **Citation Inspector** showing exact document metadata, page number, rerank score, and highlighted chunk text.

### Journey B: Knowledge Manager Uploading & Governing Documents
1. Opens `/documents`, selects target collection (e.g., *HR Policies*).
2. Uploads PDF/DOCX/MD via dropzone; sees real-time ingestion stages (`Queued -> Parsing -> Chunking -> Embedding -> Indexed`).
3. Configures collection visibility (`Org-wide` vs. `Restricted Roles`).

### Journey C: Analyst Running Autonomous Research (Research AI)
1. Opens `/research`, defines research question + selects allowed collections.
2. Tracks live LangGraph stages (`Query Planning -> Evidence Gathering -> Conflict Check -> Synthesis`).
3. Reviews final Executive Summary, Evidence Matrix, and References; exports Markdown.

### Journey D: Builder Configuring & Monitoring an Agent (Agent Studio)
1. Opens `/agents`, creates or selects an agent, configures allowed tools and collections.
2. Triggers a run with test input and inspects step-by-step trace latency, tool calls, and output.

### Journey E: Org Admin Auditing Activity
1. Opens `/admin`, switches between Users/RBAC, Audit Logs, Analytics, and Integrations tabs.
2. Filters audit logs by actor, action, or date range.
