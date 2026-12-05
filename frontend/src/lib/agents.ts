import { ApiCitation } from "@/lib/knowledge";

export interface AgentToolApi {
  name: string;
  description: string;
}

export interface AgentApi {
  id: string;
  org_id: string;
  name: string;
  role: string;
  description: string;
  system_prompt: string;
  status: "active" | "draft" | "archived";
  allowed_tools: string[];
  allowed_collection_ids: string[];
  created_at: string;
  updated_at: string;
}

export interface TraceStepApi {
  step: string;
  tool: string;
  detail: string;
  duration_ms: number;
}

export interface AgentRunApi {
  id: string;
  org_id: string;
  agent_id: string;
  input_text: string;
  output_text: string;
  status: "pending" | "running" | "completed" | "failed";
  trace_steps: TraceStepApi[];
  citations: ApiCitation[];
  duration_ms: number;
  error_message: string | null;
  created_at: string;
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

export async function fetchAgentTools(accessToken: string): Promise<AgentToolApi[]> {
  const res = await fetch(`${API_BASE}/agents/tools`, {
    headers: { Authorization: `Bearer ${accessToken}` },
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await parseError(res));
  return (await res.json()) as AgentToolApi[];
}

export async function fetchAgents(accessToken: string): Promise<AgentApi[]> {
  const res = await fetch(`${API_BASE}/agents`, {
    headers: { Authorization: `Bearer ${accessToken}` },
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await parseError(res));
  return (await res.json()) as AgentApi[];
}

export async function createAgent(
  accessToken: string,
  payload: {
    name: string;
    role: string;
    system_prompt: string;
    allowed_tools: string[];
    allowed_collection_ids: string[];
  },
): Promise<AgentApi> {
  const res = await fetch(`${API_BASE}/agents`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${accessToken}`,
    },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(await parseError(res));
  return (await res.json()) as AgentApi;
}

export async function runAgent(
  accessToken: string,
  agentId: string,
  inputText: string,
): Promise<AgentRunApi> {
  const res = await fetch(`${API_BASE}/agents/${agentId}/run`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${accessToken}`,
    },
    body: JSON.stringify({ input_text: inputText }),
  });
  if (!res.ok) throw new Error(await parseError(res));
  return (await res.json()) as AgentRunApi;
}

export async function fetchAgentRuns(accessToken: string, agentId: string): Promise<AgentRunApi[]> {
  const res = await fetch(`${API_BASE}/agents/${agentId}/runs`, {
    headers: { Authorization: `Bearer ${accessToken}` },
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await parseError(res));
  return (await res.json()) as AgentRunApi[];
}
