"use client";

import React, { useState } from "react";
import { Activity, KeyRound, ScrollText, Users } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { cn } from "@/lib/utils";

type AdminTab = "users" | "audit" | "analytics" | "integrations";

const USERS = [
  { name: "Elena Vance", email: "elena@acme.io", role: "org_admin", status: "active" },
  { name: "Marcus Chen", email: "marcus@acme.io", role: "knowledge_manager", status: "active" },
  { name: "Priya Nair", email: "priya@acme.io", role: "analyst", status: "active" },
  { name: "David Kim", email: "david@acme.io", role: "employee", status: "active" },
];

const AUDIT_LOGS = [
  { ts: "2026-12-06 00:01:12Z", actor: "priya@acme.io", action: "research.job.created", target: "res-102" },
  { ts: "2026-12-05 23:44:09Z", actor: "marcus@acme.io", action: "document.uploaded", target: "Vendor DPA v4.pdf" },
  { ts: "2026-12-05 23:18:55Z", actor: "elena@acme.io", action: "collection.acl.updated", target: "col-fin" },
];

export default function AdminPage() {
  const [tab, setTab] = useState<AdminTab>("users");

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Admin & Organization</h1>
        <p className="text-sm text-muted-foreground">
          Manage users, RBAC permissions, immutable audit trails, analytics, and provider configs.
        </p>
      </div>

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
        <Card>
          <CardHeader>
            <CardTitle>Organization Members</CardTitle>
            <CardDescription>Role-based permissions enforced at database query time.</CardDescription>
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
                {USERS.map((u) => (
                  <tr key={u.email}>
                    <td className="py-3 pr-4 font-medium">{u.name}</td>
                    <td className="py-3 pr-4 font-mono text-xs text-muted-foreground">{u.email}</td>
                    <td className="py-3 pr-4">
                      <Badge variant="secondary" className="font-mono">
                        {u.role}
                      </Badge>
                    </td>
                    <td className="py-3">
                      <Badge>{u.status}</Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      )}

      {tab === "audit" && (
        <Card>
          <CardHeader>
            <CardTitle>Audit Log Stream</CardTitle>
            <CardDescription>Append-only compliance events across the organization.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2.5 font-mono text-xs">
            {AUDIT_LOGS.map((entry, idx) => (
              <div
                key={idx}
                className="flex flex-wrap items-center justify-between gap-2 rounded-md border bg-background/60 p-3"
              >
                <span className="text-muted-foreground">{entry.ts}</span>
                <span>{entry.actor}</span>
                <Badge variant="info">{entry.action}</Badge>
                <span className="text-foreground">{entry.target}</span>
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
