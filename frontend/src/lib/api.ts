export interface ModuleStatus {
  id: string;
  name: string;
  milestone: string;
  status: string;
  description: string;
}

export interface PlatformOverview {
  platform_name: string;
  version: string;
  modules: ModuleStatus[];
}

export interface HealthStatus {
  status: string;
  service: string;
  environment: string;
  timestamp: string;
}

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api/v1";

export async function fetchHealth(): Promise<HealthStatus | null> {
  try {
    const res = await fetch(`${API_BASE}/healthz`, { cache: "no-store" });
    if (!res.ok) return null;
    return (await res.json()) as HealthStatus;
  } catch {
    return null;
  }
}

export async function fetchPlatformOverview(): Promise<PlatformOverview | null> {
  try {
    const res = await fetch(`${API_BASE}/platform/overview`, { cache: "no-store" });
    if (!res.ok) return null;
    return (await res.json()) as PlatformOverview;
  } catch {
    return null;
  }
}
