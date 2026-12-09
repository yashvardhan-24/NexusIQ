export interface AuthUser {
  id: string;
  org_id: string;
  email: string;
  full_name: string;
  role: string;
  is_active: boolean;
  created_at: string;
}

export interface AuthOrganization {
  id: string;
  name: string;
  slug: string;
  created_at: string;
}

export interface AuthSession {
  access_token: string;
  refresh_token: string;
  user: AuthUser;
  organization: AuthOrganization;
}

export interface AuditLogEntry {
  id: string;
  org_id: string;
  actor_user_id: string | null;
  action: string;
  resource_type: string;
  resource_id: string;
  details: Record<string, unknown>;
  ip_address: string | null;
  created_at: string;
}

export interface OrgAnalytics {
  total_members: number;
  active_members: number;
  total_collections: number;
  restricted_collections: number;
  total_documents: number;
  indexed_documents: number;
  failed_documents: number;
  total_chunks: number;
  total_conversations: number;
  total_messages: number;
  total_research_jobs: number;
  completed_research_jobs: number;
  total_agents: number;
  total_agent_runs: number;
  audit_events_count: number;
}

export interface OrgIntegrations {
  llm_provider: string;
  llm_model: string;
  llm_api_key_configured: boolean;
  embedding_provider: string;
  embedding_model: string;
  reranker_provider: string;
  storage_provider: string;
  ingestion_mode: string;
  default_top_k: number;
  strict_citation_mode: boolean;
  retention_days: number;
}

export interface CollectionPermissionItem {
  id: string;
  collection_id: string;
  user_id: string | null;
  role: string | null;
  access_level: string;
  created_at: string;
}

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api/v1";
const SESSION_KEY = "ekp_auth_session";
export const SESSION_CHANGE_EVENT = "ekp-session-changed";

export function getStoredSession(): AuthSession | null {
  if (typeof window === "undefined") return null;
  const raw = window.localStorage.getItem(SESSION_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as AuthSession;
  } catch {
    return null;
  }
}

export function saveSession(session: AuthSession): void {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(SESSION_KEY, JSON.stringify(session));
  window.dispatchEvent(new Event(SESSION_CHANGE_EVENT));
}

export function clearSession(): void {
  if (typeof window === "undefined") return;
  window.localStorage.removeItem(SESSION_KEY);
  window.dispatchEvent(new Event(SESSION_CHANGE_EVENT));
}

async function parseError(res: Response): Promise<string> {
  try {
    const data = (await res.json()) as { detail?: string };
    return data.detail ?? `Request failed (${res.status})`;
  } catch {
    return `Request failed (${res.status})`;
  }
}

export async function loginUser(payload: {
  org_slug: string;
  email: string;
  password: string;
}): Promise<AuthSession> {
  const res = await fetch(`${API_BASE}/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(await parseError(res));
  const data = (await res.json()) as AuthSession;
  saveSession(data);
  return data;
}

export async function registerOrganization(payload: {
  org_name: string;
  org_slug: string;
  full_name: string;
  email: string;
  password: string;
}): Promise<AuthSession> {
  const res = await fetch(`${API_BASE}/auth/register`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(await parseError(res));
  const data = (await res.json()) as AuthSession;
  saveSession(data);
  return data;
}

export async function refreshAuthSession(): Promise<AuthSession | null> {
  const current = getStoredSession();
  if (!current?.refresh_token) return null;
  const res = await fetch(`${API_BASE}/auth/refresh`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token: current.refresh_token }),
  });
  if (!res.ok) {
    clearSession();
    return null;
  }
  const updated = (await res.json()) as AuthSession;
  saveSession(updated);
  return updated;
}

export async function fetchGoogleOAuthUrl(
  orgSlug: string,
): Promise<{ url: string; configured: boolean }> {
  const res = await fetch(
    `${API_BASE}/auth/oauth/google/url?org_slug=${encodeURIComponent(orgSlug)}`,
    { cache: "no-store" },
  );
  if (!res.ok) throw new Error(await parseError(res));
  return (await res.json()) as { url: string; configured: boolean };
}

export async function exchangeGoogleOAuth(code: string, state: string): Promise<AuthSession> {
  const res = await fetch(`${API_BASE}/auth/oauth/google/callback`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ code, state }),
  });
  if (!res.ok) throw new Error(await parseError(res));
  const data = (await res.json()) as AuthSession;
  saveSession(data);
  return data;
}

export async function inviteOrgMember(
  accessToken: string,
  payload: { email: string; role: string },
): Promise<{ id: string; email: string; role: string; expires_at: string }> {
  const res = await fetch(`${API_BASE}/org/invitations`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${accessToken}`,
    },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(await parseError(res));
  return (await res.json()) as { id: string; email: string; role: string; expires_at: string };
}

export async function acceptInvitation(payload: {
  token: string;
  full_name: string;
  password: string;
}): Promise<AuthSession> {
  const res = await fetch(`${API_BASE}/auth/accept-invite`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(await parseError(res));
  const data = (await res.json()) as AuthSession;
  saveSession(data);
  return data;
}

export async function requestPasswordReset(orgSlug: string, email: string): Promise<string> {
  const res = await fetch(`${API_BASE}/auth/forgot-password`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ org_slug: orgSlug, email }),
  });
  if (!res.ok) throw new Error(await parseError(res));
  const data = (await res.json()) as { message: string };
  return data.message;
}

export async function completePasswordReset(token: string, newPassword: string): Promise<string> {
  const res = await fetch(`${API_BASE}/auth/reset-password`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ token, new_password: newPassword }),
  });
  if (!res.ok) throw new Error(await parseError(res));
  const data = (await res.json()) as { message: string };
  return data.message;
}

export async function fetchOrgMembers(accessToken: string): Promise<AuthUser[]> {
  const res = await fetch(`${API_BASE}/org/members`, {
    headers: { Authorization: `Bearer ${accessToken}` },
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await parseError(res));
  return (await res.json()) as AuthUser[];
}

export async function createOrgMember(
  accessToken: string,
  payload: { email: string; full_name: string; password: string; role: string },
): Promise<AuthUser> {
  const res = await fetch(`${API_BASE}/org/members`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${accessToken}`,
    },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(await parseError(res));
  return (await res.json()) as AuthUser;
}

export async function fetchOrgAuditLogs(
  accessToken: string,
  filters?: { action?: string; resourceType?: string },
): Promise<AuditLogEntry[]> {
  const params = new URLSearchParams({ limit: "50" });
  if (filters?.action) params.set("action", filters.action);
  if (filters?.resourceType) params.set("resource_type", filters.resourceType);
  const res = await fetch(`${API_BASE}/org/audit-logs?${params.toString()}`, {
    headers: { Authorization: `Bearer ${accessToken}` },
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await parseError(res));
  return (await res.json()) as AuditLogEntry[];
}

export async function updateOrgMember(
  accessToken: string,
  memberId: string,
  payload: { role?: string; is_active?: boolean; full_name?: string },
): Promise<AuthUser> {
  const res = await fetch(`${API_BASE}/org/members/${memberId}`, {
    method: "PATCH",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${accessToken}`,
    },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(await parseError(res));
  return (await res.json()) as AuthUser;
}

export async function fetchOrgAnalytics(accessToken: string): Promise<OrgAnalytics> {
  const res = await fetch(`${API_BASE}/org/analytics`, {
    headers: { Authorization: `Bearer ${accessToken}` },
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await parseError(res));
  return (await res.json()) as OrgAnalytics;
}

export async function fetchOrgIntegrations(accessToken: string): Promise<OrgIntegrations> {
  const res = await fetch(`${API_BASE}/org/integrations`, {
    headers: { Authorization: `Bearer ${accessToken}` },
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await parseError(res));
  return (await res.json()) as OrgIntegrations;
}

export async function updateOrgIntegrations(
  accessToken: string,
  payload: {
    default_top_k?: number;
    strict_citation_mode?: boolean;
    retention_days?: number;
  },
): Promise<OrgIntegrations> {
  const res = await fetch(`${API_BASE}/org/integrations`, {
    method: "PATCH",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${accessToken}`,
    },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(await parseError(res));
  return (await res.json()) as OrgIntegrations;
}

export async function fetchCollectionPermissions(
  accessToken: string,
  collectionId: string,
): Promise<CollectionPermissionItem[]> {
  const res = await fetch(`${API_BASE}/collections/${collectionId}/permissions`, {
    headers: { Authorization: `Bearer ${accessToken}` },
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await parseError(res));
  return (await res.json()) as CollectionPermissionItem[];
}

export async function grantCollectionPermission(
  accessToken: string,
  collectionId: string,
  payload: { user_id?: string; role?: string; access_level: string },
): Promise<CollectionPermissionItem> {
  const res = await fetch(`${API_BASE}/collections/${collectionId}/permissions`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${accessToken}`,
    },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(await parseError(res));
  return (await res.json()) as CollectionPermissionItem;
}

export async function revokeCollectionPermission(
  accessToken: string,
  collectionId: string,
  permissionId: string,
): Promise<void> {
  const res = await fetch(`${API_BASE}/collections/${collectionId}/permissions/${permissionId}`, {
    method: "DELETE",
    headers: { Authorization: `Bearer ${accessToken}` },
  });
  if (!res.ok) throw new Error(await parseError(res));
}
