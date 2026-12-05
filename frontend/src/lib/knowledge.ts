export interface ApiCitation {
  index: number;
  chunk_id: string;
  document_id: string;
  document_title: string;
  collection_id: string;
  collection_name: string;
  page_number: number;
  section_title: string;
  score: number;
  excerpt: string;
}

export interface ApiMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  citations: ApiCitation[];
  model_used: string;
  created_at: string;
}

export interface ApiConversationSummary {
  id: string;
  title: string;
  collection_ids: string[];
  created_at: string;
  updated_at: string;
}

export interface ApiConversationDetail {
  conversation: ApiConversationSummary;
  messages: ApiMessage[];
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

export async function fetchConversations(accessToken: string): Promise<ApiConversationSummary[]> {
  const res = await fetch(`${API_BASE}/knowledge/conversations`, {
    headers: { Authorization: `Bearer ${accessToken}` },
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await parseError(res));
  return (await res.json()) as ApiConversationSummary[];
}

export async function fetchConversationDetail(
  accessToken: string,
  conversationId: string,
): Promise<ApiConversationDetail> {
  const res = await fetch(`${API_BASE}/knowledge/conversations/${conversationId}`, {
    headers: { Authorization: `Bearer ${accessToken}` },
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await parseError(res));
  return (await res.json()) as ApiConversationDetail;
}

export async function streamKnowledgeAsk(
  accessToken: string,
  payload: {
    query: string;
    conversation_id?: string | null;
    collection_ids?: string[] | null;
    top_k?: number;
  },
  handlers: {
    onCitations: (data: {
      conversation_id: string;
      conversation_title: string;
      citations: ApiCitation[];
    }) => void;
    onToken: (token: string) => void;
    onDone: (data: { conversation_id: string; message_id: string; model_used: string }) => void;
  },
): Promise<void> {
  const res = await fetch(`${API_BASE}/knowledge/ask/stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${accessToken}`,
    },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(await parseError(res));
  if (!res.body) throw new Error("Streaming response body is unavailable.");

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const events = buffer.split("\n\n");
    buffer = events.pop() ?? "";

    for (const rawEvent of events) {
      const lines = rawEvent.split("\n");
      let eventType = "";
      let dataLine = "";
      for (const line of lines) {
        if (line.startsWith("event: ")) eventType = line.slice(7).trim();
        if (line.startsWith("data: ")) dataLine = line.slice(6).trim();
      }
      if (!eventType || !dataLine) continue;
      const parsed = JSON.parse(dataLine);
      if (eventType === "citations") handlers.onCitations(parsed);
      if (eventType === "token") handlers.onToken(parsed.token);
      if (eventType === "done") handlers.onDone(parsed);
    }
  }
}
