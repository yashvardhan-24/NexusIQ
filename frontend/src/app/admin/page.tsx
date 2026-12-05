"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { Activity, KeyRound, ScrollText, UserPlus, Users } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  AuditLogEntry,
  AuthSession,
  AuthUser,
  createOrgMember,
  fetchOrgAuditLogs,
  fetchOrgMembers,
  getStoredSession,
  SESSION_CHANGE_EVENT,
} from "@/lib/auth";
import { cn } from "@/lib/utils";

type AdminTab = "users" | "audit" | "analytics" | "integrations";

const PREVIEW_USERS = [
  { id: "1", full_name: "Elena Vance", email: "elena@acme.io", role: "org_admin", is_active: true },
  {
    id: "2",
    full_name: "Marcus Chen",
    email: "marcus@acme.io",
    role: "knowledge_manager",
    is_active: true,
  },
  { id: "3", full_name: "Priya Nair", email: "priya@acme.io", role: "analyst", is_active: true },
  { id: "4", full_name: "David Kim", email: "david@acme.io", role: "employee", is_active: true },
];

const PREVIEW_AUDIT_LOGS = [
  {
    id: "a1",
    created_at: "2026-12-06 00:01:12Z",
    actor_user_id: "priya@acme.io",
    action: "research.job.created",
    resource_id: "res-102",
  },
  {
    id: "a2",
    created_at: "2026-12-05 23:44:09Z",
    actor_user_id: "marcus@acme.io",
    action: "document.uploaded",
    resource_id: "Vendor DPA v4.pdf",
  },
  {
    id: "a3",
    created_at: "2026-12-05 23:18:55Z",
    actor_user_id: "elena@acme.io",
    action: "collection.acl.updated",
    resource_id: "col-fin",
  },
];

export default function AdminPage() {
  const [tab, setTab] = useState<AdminTab>("users");
  const [session, setSession] = useState<AuthSession | null>(null);
  const [members, setMembers] = useState<AuthUser[] | null>(null);
  const [auditLogs, setAuditLogs] = useState<AuditLogEntry[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [newName, setNewName] = useState("");
  const [newEmail, setNewEmail] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [newRole, setNewRole] = useState("employee");
  const [creating, setCreating] = useState(false);

  useEffect(() => {
    const sync = () => setSession(getStoredSession());
    sync();
    window.addEventListener(SESSION_CHANGE_EVENT, sync);
    return () => window.removeEventListener(SESSION_CHANGE_EVENT, sync);
  }, []);

  useEffect(() => {
    if (!session) {
      setMembers(null);
      setAuditLogs(null);
      return;
    }
    setError(null);
    fetchOrgMembers(session.access_token)
      .then(setMembers)
      .catch((err) => setError(err instanceof Error ? err.message : "Could not load members."));
    fetchOrgAuditLogs(session.access_token)
      .then(setAuditLogs)
      .catch(() => {
        /* non-admin/auditor roles receive 403 cleanly */
      });
  }, [session]);

  const handleCreateMember = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!session) return;
    setError(null);
    setCreating(true);
    try {
      const created = await createOrgMember(session.access_token, {
        full_name: newName,
        email: newEmail,
        password: newPassword,
        role: newRole,
      });
      setMembers((prev) => (prev ? [...prev, created] : [created]));
      setNewName("");
      setNewEmail("");
      setNewPassword("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create member.");
    } finally {
      setCreating(false);
    }
  };

  const displayedMembers = members ?? PREVIEW_USERS;
  const displayedLogs = auditLogs ?? PREVIEW_AUDIT_LOGS;

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Admin & Organization</h1>
          <p className="text-sm text-muted-foreground">
            Manage users, RBAC permissions, immutable audit trails, analytics, and provider configs.
          </p>
        </div>
        {!session && (
          <Link href="/login">
            <Button variant="outline" size="sm">
              Sign in as Org Admin for live data
            </Button>
          </Link>
        )}
      </div>

      {error && (
        <div className="rounded-md border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-400">
          {error}
        </div>
      )}

      {/* Tab Strip */}
      <div className="flex flex-wrap gap-2 border-b pb-3">
        {[
          { id: "users" as const, label: "Users & RBAC", icon: Users },
          { id: "audit" as const, label: "Audit Logs", icon: ScrollText },
          { id: "analytics" as const, label: "Usage Analytics", icon: Activity },
          { id: "integrations" as const, label: "Integrations", icon: KeyRound },
        ].map((item) => {
          const Icon = item.icon;
          return (
            <Button
              key={item.id}
              variant={tab === item.id ? "default" : "outline"}
              size="sm"
              onClick={() => setTab(item.id)}
              className={cn(tab === item.id && "shadow-sm")}
            >
              <Icon className="h-3.5 w-3.5" />
              {item.label}
            </Button>
          );
        })}
      </div>

      {tab === "users" && (
        <div className="space-y-4">
          {session?.user.role === "org_admin" && (
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-base">
                  <UserPlus className="h-4 w-4 text-primary" />
                  Provision Organization Member
                </CardTitle>
              </CardHeader>
              <CardContent>
                <form onSubmit={handleCreateMember} className="grid gap-3 sm:grid-cols-5">
                  <Input
                    required
                    placeholder="Full name"
                    value={newName}
                    onChange={(e) => setNewName(e.target.value)}
                  />
                  <Input
                    required
                    type="email"
                    placeholder="Work email"
                    value={newEmail}
                    onChange={(e) => setNewEmail(e.target.value)}
                  />
                  <Input
                    required
                    type="password"
                    minLength={8}
                    placeholder="Temp password"
                    value={newPassword}
                    onChange={(e) => setNewPassword(e.target.value)}
                  />
                  <select
                    value={newRole}
                    onChange={(e) => setNewRole(e.target.value)}
                    className="h-9 rounded-md border border-input bg-background px-3 text-sm"
                  >
                    <option value="employee">employee</option>
                    <option value="analyst">analyst</option>
                    <option value="knowledge_manager">knowledge_manager</option>
                    <option value="auditor">auditor</option>
                    <option value="org_admin">org_admin</option>
                  </select>
                  <Button type="submit" disabled={creating}>
                    {creating ? "Adding..." : "Add Member"}
                  </Button>
                </form>
              </CardContent>
            </Card>
          )}

          <Card>
            <CardHeader>
              <CardTitle>Organization Members</CardTitle>
              <CardDescription>
                Role-based permissions enforced at database query time.
              </CardDescription>
            </CardHeader>
            <CardContent className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b text-xs uppercase text-muted-foreground">
                    <th className="py-2 pr-4">Name</th>
                    <th className="py-2 pr-4">Email</th>
                    <th className="py-2 pr-4">Role</th>
                    <th className="py-2">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {displayedMembers.map((u) => (
                    <tr key={u.id}>
                      <td className="py-3 pr-4 font-medium">{u.full_name}</td>
                      <td className="py-3 pr-4 font-mono text-xs text-muted-foreground">
                        {u.email}
                      </td>
                      <td className="py-3 pr-4">
                        <Badge variant="secondary" className="font-mono">
                          {u.role}
                        </Badge>
                      </td>
                      <td className="py-3">
                        <Badge variant={u.is_active ? "default" : "destructive"}>
                          {u.is_active ? "active" : "inactive"}
                        </Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>
        </div>
      )}

      {tab === "audit" && (
        <Card>
          <CardHeader>
            <CardTitle>Audit Log Stream</CardTitle>
            <CardDescription>Append-only compliance events across the organization.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2.5 font-mono text-xs">
            {displayedLogs.map((entry) => (
              <div
                key={entry.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-md border bg-background/60 p-3"
              >
                <span className="text-muted-foreground">{entry.created_at}</span>
                <span>{entry.actor_user_id ?? "system"}</span>
                <Badge variant="info">{entry.action}</Badge>
                <span className="text-foreground">{entry.resource_id}</span>
              </div>
            ))}
          </CardContent>
        </Card>
      )}

      {tab === "analytics" && (
        <div className="grid gap-4 sm:grid-cols-3">
          <Card>
            <CardHeader>
              <CardDescription>Queries (30d)</CardDescription>
              <CardTitle className="text-2xl">14,280</CardTitle>
            </CardHeader>
          </Card>
          <Card>
            <CardHeader>
              <CardDescription>Median Retrieval Latency</CardDescription>
              <CardTitle className="text-2xl">240 ms</CardTitle>
            </CardHeader>
          </Card>
          <Card>
            <CardHeader>
              <CardDescription>Vector Chunks Stored</CardDescription>
              <CardTitle className="text-2xl">94,120</CardTitle>
            </CardHeader>
          </Card>
        </div>
      )}

      {tab === "integrations" && (
        <div className="grid gap-4 sm:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle className="text-base">LLM & Embedding Providers</CardTitle>
              <CardDescription>Configured via abstract provider adapters</CardDescription>
            </CardHeader>
            <CardContent className="space-y-2 text-sm">
              <div className="flex items-center justify-between">
                <span>Chat Model</span>
                <Badge variant="secondary">OpenAI (gpt-4o-mini)</Badge>
              </div>
              <div className="flex items-center justify-between">
                <span>Embeddings</span>
                <Badge variant="secondary">text-embedding-3-small</Badge>
              </div>
              <div className="flex items-center justify-between">
                <span>Reranker</span>
                <Badge variant="secondary">RerankerProvider Adapter</Badge>
              </div>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Storage & Vector Runtime</CardTitle>
              <CardDescription>Infrastructure backends</CardDescription>
            </CardHeader>
            <CardContent className="space-y-2 text-sm">
              <div className="flex items-center justify-between">
                <span>Primary + Vector DB</span>
                <Badge>PostgreSQL + pgvector</Badge>
              </div>
              <div className="flex items-center justify-between">
                <span>Queue Broker</span>
                <Badge>Redis + Celery</Badge>
              </div>
              <div className="flex items-center justify-between">
                <span>Object Store</span>
                <Badge>S3 / MinIO</Badge>
              </div>
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
