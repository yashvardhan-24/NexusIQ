import { ApiCitation } from "@/lib/knowledge";

export interface ResearchFindingApi {
  claim: string;
  citation_index: number;
  source: string;
  confidence: string;
}

export interface ResearchJobApi {
  id: string;
  org_id: string;
  user_id: string;
  title: string;
  query: string;
  collection_ids: string[];
  status: "pending" | "planning" | "gathering" | "analyzing" | "synthesizing" | "completed" | "failed";
  progress: number;
  plan: { sub_queries?: string[] };
  findings: ResearchFindingApi[];
  conflicts: string[];
  citations: ApiCitation[];
  report_markdown: string;
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api/v1";

async function parseError(res: Response): Promise<string> {
  try {
    const data = (await res.json()) as { detail?: string };
    return data.detail ?? `Request failed (${res.status})`;
  } catch {
    return `Request failed (${res.status})`;
  }
}

export async function fetchResearchJobs(accessToken: string): Promise<ResearchJobApi[]> {
  const res = await fetch(`${API_BASE}/research/jobs`, {
    headers: { Authorization: `Bearer ${accessToken}` },
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await parseError(res));
  return (await res.json()) as ResearchJobApi[];
}

export async function createResearchJob(
  accessToken: string,
  payload: {
    query: string;
    title?: string;
    collection_ids?: string[];
    include_web_search?: boolean;
  },
): Promise<ResearchJobApi> {
  const res = await fetch(`${API_BASE}/research/jobs`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${accessToken}`,
    },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(await parseError(res));
  return (await res.json()) as ResearchJobApi;
}

export async function exportResearchMarkdown(
  accessToken: string,
  jobId: string,
): Promise<string> {
  const res = await fetch(`${API_BASE}/research/jobs/${jobId}/export`, {
    headers: { Authorization: `Bearer ${accessToken}` },
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await parseError(res));
  return await res.text();
}
