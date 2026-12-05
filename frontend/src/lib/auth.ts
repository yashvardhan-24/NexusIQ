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

export async function fetchOrgAuditLogs(accessToken: string): Promise<AuditLogEntry[]> {
  const res = await fetch(`${API_BASE}/org/audit-logs?limit=50`, {
    headers: { Authorization: `Bearer ${accessToken}` },
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await parseError(res));
  return (await res.json()) as AuditLogEntry[];
}
