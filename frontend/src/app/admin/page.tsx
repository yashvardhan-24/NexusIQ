"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { Activity, FolderLock, KeyRound, ScrollText, Trash2, UserPlus, Users } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  AuditLogEntry,
  AuthSession,
  AuthUser,
  CollectionPermissionItem,
  createOrgMember,
  fetchCollectionPermissions,
  fetchOrgAnalytics,
  fetchOrgAuditLogs,
  fetchOrgIntegrations,
  fetchOrgMembers,
  getStoredSession,
  grantCollectionPermission,
  inviteOrgMember,
  OrgAnalytics,
  OrgIntegrations,
  revokeCollectionPermission,
  SESSION_CHANGE_EVENT,
  updateOrgIntegrations,
  updateOrgMember,
} from "@/lib/auth";
import { CollectionApiItem, fetchCollections } from "@/lib/documents";
import { cn } from "@/lib/utils";

type AdminTab = "users" | "acls" | "audit" | "analytics" | "integrations";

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
  const [analytics, setAnalytics] = useState<OrgAnalytics | null>(null);
  const [integrations, setIntegrations] = useState<OrgIntegrations | null>(null);
  const [collections, setCollections] = useState<CollectionApiItem[]>([]);
  const [selectedColId, setSelectedColId] = useState<string>("");
  const [permissions, setPermissions] = useState<CollectionPermissionItem[]>([]);
  const [grantRole, setGrantRole] = useState("analyst");
  const [grantLevel, setGrantLevel] = useState("read");

  const [auditActionFilter, setAuditActionFilter] = useState("");
  const [topKInput, setTopKInput] = useState("5");
  const [retentionInput, setRetentionInput] = useState("365");
  const [strictCitations, setStrictCitations] = useState(true);

  const [error, setError] = useState<string | null>(null);
  const [newName, setNewName] = useState("");
  const [newEmail, setNewEmail] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [newRole, setNewRole] = useState("employee");
  const [creating, setCreating] = useState(false);
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState("employee");
  const [inviteNotice, setInviteNotice] = useState<string | null>(null);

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
      setAnalytics(null);
      setIntegrations(null);
      setCollections([]);
      return;
    }
    setError(null);
    fetchOrgMembers(session.access_token)
      .then(setMembers)
      .catch((err) => setError(err instanceof Error ? err.message : "Could not load members."));
    fetchOrgAuditLogs(session.access_token)
      .then(setAuditLogs)
      .catch(() => {});
    fetchOrgAnalytics(session.access_token)
      .then(setAnalytics)
      .catch(() => {});
    fetchOrgIntegrations(session.access_token)
      .then((cfg) => {
        setIntegrations(cfg);
        setTopKInput(String(cfg.default_top_k));
        setRetentionInput(String(cfg.retention_days));
        setStrictCitations(cfg.strict_citation_mode);
      })
      .catch(() => {});
    fetchCollections(session.access_token)
      .then((cols) => {
        setCollections(cols);
        const restricted = cols.find((c) => c.visibility === "restricted") ?? cols[0];
        if (restricted) setSelectedColId(restricted.id);
      })
      .catch(() => {});
  }, [session]);

  useEffect(() => {
    if (!session || !selectedColId) {
      setPermissions([]);
      return;
    }
    fetchCollectionPermissions(session.access_token, selectedColId)
      .then(setPermissions)
      .catch(() => setPermissions([]));
  }, [session, selectedColId]);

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

  const handleInviteMember = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!session) return;
    setError(null);
    setInviteNotice(null);
    try {
      const invited = await inviteOrgMember(session.access_token, {
        email: inviteEmail,
        role: inviteRole,
      });
      setInviteNotice(`Invitation email dispatched to ${invited.email} (${invited.role}).`);
      setInviteEmail("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to send invitation.");
    }
  };

  const handleToggleActive = async (member: AuthUser) => {
    if (!session) return;
    setError(null);
    try {
      const updated = await updateOrgMember(session.access_token, member.id, {
        is_active: !member.is_active,
      });
      setMembers((prev) => (prev ? prev.map((m) => (m.id === updated.id ? updated : m)) : prev));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update member.");
    }
  };

  const handleRoleChange = async (member: AuthUser, role: string) => {
    if (!session) return;
    setError(null);
    try {
      const updated = await updateOrgMember(session.access_token, member.id, { role });
      setMembers((prev) => (prev ? prev.map((m) => (m.id === updated.id ? updated : m)) : prev));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update member role.");
    }
  };

  const handleFilterAudit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!session) return;
    try {
      const logs = await fetchOrgAuditLogs(session.access_token, { action: auditActionFilter });
      setAuditLogs(logs);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to filter audit logs.");
    }
  };

  const handleGrantRoleAcl = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!session || !selectedColId) return;
    setError(null);
    try {
      const perm = await grantCollectionPermission(session.access_token, selectedColId, {
        role: grantRole,
        access_level: grantLevel,
      });
      setPermissions((prev) => [...prev, perm]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to grant permission.");
    }
  };

  const handleRevokeAcl = async (permId: string) => {
    if (!session || !selectedColId) return;
    setError(null);
    try {
      await revokeCollectionPermission(session.access_token, selectedColId, permId);
      setPermissions((prev) => prev.filter((p) => p.id !== permId));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to revoke permission.");
    }
  };

  const handleSaveIntegrations = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!session) return;
    setError(null);
    try {
      const updated = await updateOrgIntegrations(session.access_token, {
        default_top_k: Number(topKInput),
        retention_days: Number(retentionInput),
        strict_citation_mode: strictCitations,
      });
      setIntegrations(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save integration settings.");
    }
  };

  const isAdmin = session?.user.role === "org_admin";
  const displayedMembers = members ?? PREVIEW_USERS;
  const displayedLogs = auditLogs ?? PREVIEW_AUDIT_LOGS;

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Admin & Organization</h1>
          <p className="text-sm text-muted-foreground">
            Manage users, RBAC permissions, collection ACLs, audit trails, analytics, and
            integrations.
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
          { id: "acls" as const, label: "Collection ACLs", icon: FolderLock },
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
          {isAdmin && (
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

          {isAdmin && (
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Send Email Invitation</CardTitle>
                <CardDescription>
                  Dispatches an onboarding link via configured SMTP / Resend / Mailpit provider.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                <form onSubmit={handleInviteMember} className="grid gap-3 sm:grid-cols-3">
                  <Input
                    required
                    type="email"
                    placeholder="invitee@company.com"
                    value={inviteEmail}
                    onChange={(e) => setInviteEmail(e.target.value)}
                  />
                  <select
                    value={inviteRole}
                    onChange={(e) => setInviteRole(e.target.value)}
                    className="h-9 rounded-md border border-input bg-background px-3 text-sm"
                  >
                    <option value="employee">employee</option>
                    <option value="analyst">analyst</option>
                    <option value="knowledge_manager">knowledge_manager</option>
                    <option value="auditor">auditor</option>
                  </select>
                  <Button type="submit" variant="outline">
                    Send Invite Email
                  </Button>
                </form>
                {inviteNotice && <p className="text-xs text-primary">{inviteNotice}</p>}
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
                    <th className="py-2 pr-4">Status</th>
                    {isAdmin && <th className="py-2">Action</th>}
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
                        {isAdmin && "org_id" in u ? (
                          <select
                            value={u.role}
                            onChange={(e) => handleRoleChange(u as AuthUser, e.target.value)}
                            className="h-8 rounded border border-input bg-background px-2 font-mono text-xs"
                          >
                            <option value="employee">employee</option>
                            <option value="analyst">analyst</option>
                            <option value="knowledge_manager">knowledge_manager</option>
                            <option value="auditor">auditor</option>
                            <option value="org_admin">org_admin</option>
                          </select>
                        ) : (
                          <Badge variant="secondary" className="font-mono">
                            {u.role}
                          </Badge>
                        )}
                      </td>
                      <td className="py-3 pr-4">
                        <Badge variant={u.is_active ? "default" : "destructive"}>
                          {u.is_active ? "active" : "inactive"}
                        </Badge>
                      </td>
                      {isAdmin && "org_id" in u && (
                        <td className="py-3">
                          <Button
                            variant="outline"
                            size="sm"
                            onClick={() => handleToggleActive(u as AuthUser)}
                            disabled={u.id === session?.user.id}
                          >
                            {u.is_active ? "Deactivate" : "Activate"}
                          </Button>
                        </td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>
        </div>
      )}

      {tab === "acls" && (
        <Card>
          <CardHeader>
            <CardTitle>Collection Access Control Lists</CardTitle>
            <CardDescription>
              Grant or revoke explicit role permissions on restricted collections.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {session ? (
              <>
                <div className="grid gap-3 sm:grid-cols-4">
                  <select
                    value={selectedColId}
                    onChange={(e) => setSelectedColId(e.target.value)}
                    className="h-9 rounded-md border border-input bg-background px-3 text-sm"
                  >
                    {collections.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name} ({c.visibility})
                      </option>
                    ))}
                  </select>
                  <select
                    value={grantRole}
                    onChange={(e) => setGrantRole(e.target.value)}
                    className="h-9 rounded-md border border-input bg-background px-3 text-sm"
                  >
                    <option value="employee">employee</option>
                    <option value="analyst">analyst</option>
                    <option value="knowledge_manager">knowledge_manager</option>
                  </select>
                  <select
                    value={grantLevel}
                    onChange={(e) => setGrantLevel(e.target.value)}
                    className="h-9 rounded-md border border-input bg-background px-3 text-sm"
                  >
                    <option value="read">read</option>
                    <option value="write">write</option>
                  </select>
                  <Button onClick={handleGrantRoleAcl}>Grant Role ACL</Button>
                </div>
                <div className="space-y-2">
                  {permissions.length === 0 ? (
                    <p className="text-xs text-muted-foreground">
                      No explicit ACL overrides on this collection.
                    </p>
                  ) : (
                    permissions.map((perm) => (
                      <div
                        key={perm.id}
                        className="flex items-center justify-between rounded-md border bg-background/60 p-2.5 text-xs"
                      >
                        <span className="font-mono">
                          {perm.role ? `role:${perm.role}` : `user:${perm.user_id}`} ·{" "}
                          {perm.access_level}
                        </span>
                        <Button
                          variant="ghost"
                          size="icon"
                          onClick={() => handleRevokeAcl(perm.id)}
                          aria-label="Revoke permission"
                        >
                          <Trash2 className="h-3.5 w-3.5 text-rose-400" />
                        </Button>
                      </div>
                    ))
                  )}
                </div>
              </>
            ) : (
              <p className="text-sm text-muted-foreground">
                Sign in as an Org Admin or Knowledge Manager to manage collection ACLs.
              </p>
            )}
          </CardContent>
        </Card>
      )}

      {tab === "audit" && (
        <Card>
          <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <CardTitle>Audit Log Stream</CardTitle>
              <CardDescription>Append-only compliance events across the organization.</CardDescription>
            </div>
            {session && (
              <form onSubmit={handleFilterAudit} className="flex gap-2">
                <Input
                  placeholder="Filter action (e.g. member.)"
                  value={auditActionFilter}
                  onChange={(e) => setAuditActionFilter(e.target.value)}
                  className="w-52"
                />
                <Button type="submit" size="sm" variant="outline">
                  Filter
                </Button>
              </form>
            )}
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
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Card>
            <CardHeader>
              <CardDescription>Documents Indexed</CardDescription>
              <CardTitle className="text-2xl">
                {analytics ? `${analytics.indexed_documents} / ${analytics.total_documents}` : "318"}
              </CardTitle>
            </CardHeader>
          </Card>
          <Card>
            <CardHeader>
              <CardDescription>Vector Chunks Stored</CardDescription>
              <CardTitle className="text-2xl">
                {analytics ? analytics.total_chunks : "94,120"}
              </CardTitle>
            </CardHeader>
          </Card>
          <Card>
            <CardHeader>
              <CardDescription>Knowledge Conversations</CardDescription>
              <CardTitle className="text-2xl">
                {analytics ? `${analytics.total_conversations} (${analytics.total_messages} msgs)` : "14,280"}
              </CardTitle>
            </CardHeader>
          </Card>
          <Card>
            <CardHeader>
              <CardDescription>Research Jobs / Agent Runs</CardDescription>
              <CardTitle className="text-2xl">
                {analytics
                  ? `${analytics.completed_research_jobs} / ${analytics.total_agent_runs}`
                  : "2 / 48"}
              </CardTitle>
            </CardHeader>
          </Card>
        </div>
      )}

      {tab === "integrations" && (
        <div className="grid gap-4 sm:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Runtime Providers</CardTitle>
              <CardDescription>Configured via abstract provider adapters</CardDescription>
            </CardHeader>
            <CardContent className="space-y-2 text-sm">
              <div className="flex items-center justify-between">
                <span>LLM Provider</span>
                <Badge variant="secondary">
                  {integrations ? `${integrations.llm_provider} (${integrations.llm_model})` : "openai (gpt-4o-mini)"}
                </Badge>
              </div>
              <div className="flex items-center justify-between">
                <span>Embeddings</span>
                <Badge variant="secondary">
                  {integrations
                    ? `${integrations.embedding_provider} (${integrations.embedding_model})`
                    : "text-embedding-3-small"}
                </Badge>
              </div>
              <div className="flex items-center justify-between">
                <span>Reranker / Storage</span>
                <Badge variant="secondary">
                  {integrations
                    ? `${integrations.reranker_provider} / ${integrations.storage_provider}`
                    : "heuristic / local"}
                </Badge>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="text-base">Organization Governance Settings</CardTitle>
              <CardDescription>Retrieval defaults and audit retention policy</CardDescription>
            </CardHeader>
            <CardContent>
              {session ? (
                <form onSubmit={handleSaveIntegrations} className="space-y-3 text-sm">
                  <div className="flex items-center justify-between gap-4">
                    <label htmlFor="topK">Default Top-K Chunks</label>
                    <Input
                      id="topK"
                      type="number"
                      min={1}
                      max={20}
                      value={topKInput}
                      onChange={(e) => setTopKInput(e.target.value)}
                      className="w-24"
                    />
                  </div>
                  <div className="flex items-center justify-between gap-4">
                    <label htmlFor="retention">Audit Retention (days)</label>
                    <Input
                      id="retention"
                      type="number"
                      min={7}
                      max={3650}
                      value={retentionInput}
                      onChange={(e) => setRetentionInput(e.target.value)}
                      className="w-24"
                    />
                  </div>
                  <label className="flex items-center justify-between gap-4">
                    <span>Strict Citation Grounding</span>
                    <input
                      type="checkbox"
                      checked={strictCitations}
                      onChange={(e) => setStrictCitations(e.target.checked)}
                    />
                  </label>
                  {isAdmin && (
                    <Button type="submit" size="sm">
                      Save Settings
                    </Button>
                  )}
                </form>
              ) : (
                <p className="text-sm text-muted-foreground">
                  Sign in as Org Admin to update organization governance settings.
                </p>
              )}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
