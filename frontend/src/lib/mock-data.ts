export interface Citation {
  index: number;
  documentTitle: string;
  collection: string;
  pageNumber: number;
  sectionTitle: string;
  score: number;
  excerpt: string;
}

export interface ConversationMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  timestamp: string;
  citations?: Citation[];
}

export interface CollectionItem {
  id: string;
  name: string;
  visibility: "org_wide" | "restricted";
  documentCount: number;
  description: string;
}

export interface DocumentRecord {
  id: string;
  title: string;
  collection: string;
  mimeType: string;
  sizeLabel: string;
  pages: number;
  status: "indexed" | "embedding" | "parsing" | "failed";
  updatedAt: string;
}

export interface ResearchJobPreview {
  id: string;
  title: string;
  status: "completed" | "synthesizing" | "gathering";
  collections: string[];
  progress: number;
  updatedAt: string;
  stages: { label: string; state: "done" | "active" | "pending" }[];
  summary: string;
  findings: { claim: string; source: string; confidence: "High" | "Medium" }[];
}

export interface AgentDefinitionPreview {
  id: string;
  name: string;
  role: string;
  status: "active" | "draft";
  tools: string[];
  collections: string[];
  lastRun: string;
  successRate: string;
}

export const PREVIEW_COLLECTIONS: CollectionItem[] = [
  {
    id: "col-hr",
    name: "HR & People Policies",
    visibility: "org_wide",
    documentCount: 42,
    description: "Employee handbooks, leave policies, benefits, and onboarding guides.",
  },
  {
    id: "col-eng",
    name: "Engineering Architecture",
    visibility: "org_wide",
    documentCount: 184,
    description: "RFCs, system design docs, runbooks, and security standards.",
  },
  {
    id: "col-fin",
    name: "Finance & Board Reporting",
    visibility: "restricted",
    documentCount: 29,
    description: "Quarterly earnings, audit disclosures, and treasury guidelines.",
  },
  {
    id: "col-legal",
    name: "Legal & Compliance",
    visibility: "restricted",
    documentCount: 63,
    description: "MSAs, DPAs, SOC2 policies, and vendor contracts.",
  },
];

export const PREVIEW_CITATIONS: Citation[] = [
  {
    index: 1,
    documentTitle: "Global Employee Handbook 2026.pdf",
    collection: "HR & People Policies",
    pageNumber: 18,
    sectionTitle: "4.2 Tenure-Based Paid & Sabbatical Leave",
    score: 0.94,
    excerpt:
      "Full-time employees who complete twenty-four (24) months of continuous service qualify for 22 days of annual paid leave plus 5 days of tenure-linked personal recharge leave per calendar year.",
  },
  {
    index: 2,
    documentTitle: "Regional Leave Addendum - APAC & EMEA.pdf",
    collection: "HR & People Policies",
    pageNumber: 6,
    sectionTitle: "2.1 Carryover & Approval Workflow",
    score: 0.89,
    excerpt:
      "Up to 5 unused annual leave days may carry over into Q1 of the following fiscal year. Requests exceeding 10 consecutive business days require manager and HRBP sign-off.",
  },
];

export const PREVIEW_CONVERSATION: ConversationMessage[] = [
  {
    id: "m1",
    role: "user",
    content: "What is our company's leave policy for employees who have completed two years?",
    timestamp: "10:14 AM",
  },
  {
    id: "m2",
    role: "assistant",
    content:
      "Employees who have completed **24 months of continuous service** receive **22 days of annual paid leave** along with **5 additional tenure-linked recharge days** per calendar year [1]. Up to **5 unused annual leave days** can carry over into Q1 of the next fiscal year, and any absence longer than 10 consecutive business days requires both manager and HRBP approval [2].",
    timestamp: "10:14 AM",
    citations: PREVIEW_CITATIONS,
  },
];

export const PREVIEW_DOCUMENTS: DocumentRecord[] = [
  {
    id: "doc-1",
    title: "Global Employee Handbook 2026.pdf",
    collection: "HR & People Policies",
    mimeType: "PDF",
    sizeLabel: "4.2 MB",
    pages: 64,
    status: "indexed",
    updatedAt: "2h ago",
  },
  {
    id: "doc-2",
    title: "Zero-Trust Network Architecture RFC-042.md",
    collection: "Engineering Architecture",
    mimeType: "Markdown",
    sizeLabel: "184 KB",
    pages: 14,
    status: "indexed",
    updatedAt: "5h ago",
  },
  {
    id: "doc-3",
    title: "Q3 Financial Risk & Controls Memo.docx",
    collection: "Finance & Board Reporting",
    mimeType: "DOCX",
    sizeLabel: "1.9 MB",
    pages: 28,
    status: "embedding",
    updatedAt: "4m ago",
  },
  {
    id: "doc-4",
    title: "Vendor DPA Standard Clauses v4.pdf",
    collection: "Legal & Compliance",
    mimeType: "PDF",
    sizeLabel: "2.7 MB",
    pages: 39,
    status: "parsing",
    updatedAt: "1m ago",
  },
];

export const PREVIEW_RESEARCH_JOBS: ResearchJobPreview[] = [
  {
    id: "res-101",
    title: "SOC2 & Zero-Trust Readiness Gap Assessment",
    status: "completed",
    collections: ["Engineering Architecture", "Legal & Compliance"],
    progress: 100,
    updatedAt: "Today, 09:40 AM",
    stages: [
      { label: "Query Planning", state: "done" },
      { label: "Parallel Retrieval", state: "done" },
      { label: "Conflict & Gap Analysis", state: "done" },
      { label: "Report Synthesis", state: "done" },
    ],
    summary:
      "Cross-document synthesis across 18 engineering RFCs and 9 compliance policies identified 4 aligned controls and 2 documentation gaps around key rotation SLAs.",
    findings: [
      {
        claim: "Service-to-service mTLS is enforced across all production clusters.",
        source: "Zero-Trust Network Architecture RFC-042.md (p. 7)",
        confidence: "High",
      },
      {
        claim: "Vendor DPA requires 90-day rotation audit logs, whereas internal runbook specifies 180 days.",
        source: "Vendor DPA Standard Clauses v4.pdf (p. 21)",
        confidence: "High",
      },
    ],
  },
  {
    id: "res-102",
    title: "APAC vs EMEA Benefits Parity Analysis",
    status: "synthesizing",
    collections: ["HR & People Policies"],
    progress: 75,
    updatedAt: "Running now",
    stages: [
      { label: "Query Planning", state: "done" },
      { label: "Parallel Retrieval", state: "done" },
      { label: "Conflict & Gap Analysis", state: "done" },
      { label: "Report Synthesis", state: "active" },
    ],
    summary: "Synthesizing regional leave, parental benefits, and carryover policies.",
    findings: [],
  },
];

export const PREVIEW_AGENTS: AgentDefinitionPreview[] = [
  {
    id: "ag-1",
    name: "Policy Compliance Reviewer",
    role: "Checks new SOP drafts against Legal & HR policies",
    status: "active",
    tools: ["knowledge_search", "structured_extract", "citation_verify"],
    collections: ["HR & People Policies", "Legal & Compliance"],
    lastRun: "18m ago",
    successRate: "98.4%",
  },
  {
    id: "ag-2",
    name: "Architecture RFC Synthesizer",
    role: "Summarizes engineering RFCs and flags security dependencies",
    status: "active",
    tools: ["knowledge_search", "document_summarize", "research_subtask"],
    collections: ["Engineering Architecture"],
    lastRun: "2h ago",
    successRate: "96.1%",
  },
  {
    id: "ag-3",
    name: "Vendor Contract Risk Extractor",
    role: "Extracts indemnity caps, SLA penalties, and renewal windows",
    status: "draft",
    tools: ["knowledge_search", "structured_extract"],
    collections: ["Legal & Compliance", "Finance & Board Reporting"],
    lastRun: "Never",
    successRate: "—",
  },
];
