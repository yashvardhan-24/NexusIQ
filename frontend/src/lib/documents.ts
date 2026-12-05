export interface CollectionApiItem {
  id: string;
  org_id: string;
  name: string;
  description: string;
  visibility: "org_wide" | "restricted";
  created_by: string | null;
  created_at: string;
}

export interface DocumentApiItem {
  id: string;
  org_id: string;
  collection_id: string;
  title: string;
  filename: string;
  mime_type: string;
  size_bytes: number;
  status: "pending" | "parsing" | "chunking" | "embedding" | "indexed" | "failed";
  error_message: string | null;
  page_count: number;
  chunk_count: number;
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

export async function fetchCollections(accessToken: string): Promise<CollectionApiItem[]> {
  const res = await fetch(`${API_BASE}/collections`, {
    headers: { Authorization: `Bearer ${accessToken}` },
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await parseError(res));
  return (await res.json()) as CollectionApiItem[];
}

export async function createCollection(
  accessToken: string,
  payload: { name: string; description: string; visibility: "org_wide" | "restricted" },
): Promise<CollectionApiItem> {
  const res = await fetch(`${API_BASE}/collections`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${accessToken}`,
    },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(await parseError(res));
  return (await res.json()) as CollectionApiItem;
}

export async function fetchDocuments(
  accessToken: string,
  collectionId?: string,
): Promise<DocumentApiItem[]> {
  const query = collectionId ? `?collection_id=${encodeURIComponent(collectionId)}` : "";
  const res = await fetch(`${API_BASE}/documents${query}`, {
    headers: { Authorization: `Bearer ${accessToken}` },
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await parseError(res));
  return (await res.json()) as DocumentApiItem[];
}

export async function uploadDocument(
  accessToken: string,
  payload: { collectionId: string; file: File; title?: string },
): Promise<DocumentApiItem> {
  const form = new FormData();
  form.append("collection_id", payload.collectionId);
  form.append("file", payload.file);
  if (payload.title) form.append("title", payload.title);

  const res = await fetch(`${API_BASE}/documents/upload`, {
    method: "POST",
    headers: { Authorization: `Bearer ${accessToken}` },
    body: form,
  });
  if (!res.ok) throw new Error(await parseError(res));
  return (await res.json()) as DocumentApiItem;
}

export async function deleteDocument(accessToken: string, documentId: string): Promise<void> {
  const res = await fetch(`${API_BASE}/documents/${documentId}`, {
    method: "DELETE",
    headers: { Authorization: `Bearer ${accessToken}` },
  });
  if (!res.ok) throw new Error(await parseError(res));
}
