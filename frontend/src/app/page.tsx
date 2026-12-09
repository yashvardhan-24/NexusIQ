"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowRight,
  Bot,
  FileCheck2,
  FlaskConical,
  Lock,
  MessageSquareText,
  Search,
  ShieldCheck,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  AuthSession,
  fetchOrgAnalytics,
  getStoredSession,
  OrgAnalytics,
  SESSION_CHANGE_EVENT,
} from "@/lib/auth";
import { CollectionApiItem, fetchCollections } from "@/lib/documents";
import { PREVIEW_COLLECTIONS, PREVIEW_RESEARCH_JOBS } from "@/lib/mock-data";
import { fetchResearchJobs, ResearchJobApi } from "@/lib/research";

const MODULES = [
  {
    num: "01",
    name: "Knowledge AI",
    href: "/knowledge",
    icon: MessageSquareText,
    badge: "Core module",
    description:
      "Permission-scoped semantic search, conversational Q&A, verifiable page citations, and document collections.",
  },
  {
    num: "02",
    name: "Research AI",
    href: "/research",
    icon: FlaskConical,
    badge: "Core module",
    description:
      "Multi-source autonomous research, conflict detection, structured report synthesis, and full references.",
  },
  {
    num: "03",
    name: "Agent Studio",
    href: "/agents",
    icon: Bot,
    badge: "Advanced module",
    description:
      "Configurable enterprise agents, sandboxed tools, multi-step workflows, and execution traces.",
  },
  {
    num: "04",
    name: "Admin & Organization",
    href: "/admin",
    icon: ShieldCheck,
    badge: "Core module",
    description:
      "User management, RBAC & collection ACLs, audit logs, usage analytics, and provider integrations.",
  },
];

export default function OverviewPage() {
  const [quickPrompt, setQuickPrompt] = useState("");
  const [session, setSession] = useState<AuthSession | null>(null);
  const [collections, setCollections] = useState<CollectionApiItem[] | null>(null);
  const [jobs, setJobs] = useState<ResearchJobApi[] | null>(null);
  const [analytics, setAnalytics] = useState<OrgAnalytics | null>(null);
  const router = useRouter();

  useEffect(() => {
    const sync = () => setSession(getStoredSession());
    sync();
    window.addEventListener(SESSION_CHANGE_EVENT, sync);
    return () => window.removeEventListener(SESSION_CHANGE_EVENT, sync);
  }, []);

  useEffect(() => {
    if (!session) {
      setCollections(null);
      setJobs(null);
      setAnalytics(null);
      return;
    }
    fetchCollections(session.access_token).then(setCollections).catch(() => {});
    fetchResearchJobs(session.access_token).then(setJobs).catch(() => {});
    fetchOrgAnalytics(session.access_token).then(setAnalytics).catch(() => {});
  }, [session]);

  const handleQuickAsk = (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = quickPrompt.trim();
    if (!trimmed) return;
    router.push(`/knowledge?q=${encodeURIComponent(trimmed)}`);
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      {/* Hero Ask Bar */}
      <Card className="border-primary/25 bg-gradient-to-br from-card via-card to-primary/5">
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <Badge>{session ? session.organization.name : "Enterprise Intelligence"}</Badge>
            <span className="font-mono text-xs text-muted-foreground">
              {collections ? `${collections.length} authorized collections` : "4 authorized collections"}
              {analytics ? ` · ${analytics.indexed_documents} indexed documents` : " · 318 indexed documents"}
            </span>
          </div>
          <CardTitle className="pt-2 text-2xl">
            Enterprise Knowledge & Research Intelligence
          </CardTitle>
          <CardDescription>
            Ask grounded questions across permitted company knowledge, launch multi-source research,
            or orchestrate enterprise agents.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleQuickAsk} className="flex flex-col gap-2 sm:flex-row">
            <div className="relative flex-1">
              <Search className="absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
              <Input
                value={quickPrompt}
                onChange={(e) => setQuickPrompt(e.target.value)}
                placeholder='e.g. "What is our leave policy for employees who have completed two years?"'
                className="pl-9"
              />
            </div>
            <Button type="submit">
              Ask Knowledge AI
              <ArrowRight className="h-4 w-4" />
            </Button>
          </form>
        </CardContent>
      </Card>

      {/* KPI Strip */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Indexed Documents</CardDescription>
            <CardTitle className="text-2xl font-bold">
              {analytics ? analytics.indexed_documents : "318"}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-muted-foreground">
            {analytics
              ? `${analytics.total_chunks} vector chunks across ${analytics.total_collections} collections`
              : "99.4% ingestion success across 4 collections"}
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardDescription>
              {analytics ? "Active Agents / Runs" : "Citation Grounding"}
            </CardDescription>
            <CardTitle className="text-2xl font-bold text-primary">
              {analytics ? `${analytics.total_agents} / ${analytics.total_agent_runs}` : "Preview"}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-muted-foreground">
            {analytics
              ? `${analytics.total_conversations} Knowledge AI threads`
              : "Sign in to view live organization metrics"}
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Research Jobs</CardDescription>
            <CardTitle className="text-2xl font-bold">
              {jobs ? jobs.length : "2"}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-muted-foreground">
            LangGraph multi-step synthesis pipelines
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Access Boundary</CardDescription>
            <CardTitle className="flex items-center gap-2 text-xl font-bold">
              <Lock className="h-4 w-4 text-violet-400" />
              Org + ACL
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-muted-foreground">
            Pre-retrieval database filtering active
          </CardContent>
        </Card>
      </div>

      {/* 4 Core Application Modules */}
      <div>
        <h2 className="mb-3 text-sm font-semibold uppercase tracking-wider text-muted-foreground">
          Application Modules
        </h2>
        <div className="grid gap-4 md:grid-cols-2">
          {MODULES.map((mod) => {
            const Icon = mod.icon;
            return (
              <Link key={mod.num} href={mod.href} className="group block">
                <Card className="h-full transition-colors group-hover:border-primary/50">
                  <CardHeader>
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2.5">
                        <div className="flex h-9 w-9 items-center justify-center rounded-md bg-primary/10 text-primary">
                          <Icon className="h-4 w-4" />
                        </div>
                        <div>
                          <div className="font-mono text-[11px] text-muted-foreground">
                            {mod.num}
                          </div>
                          <CardTitle>{mod.name}</CardTitle>
                        </div>
                      </div>
                      <Badge variant={mod.num === "03" ? "info" : "default"}>{mod.badge}</Badge>
                    </div>
                  </CardHeader>
                  <CardContent>
                    <p className="text-sm text-muted-foreground">{mod.description}</p>
                  </CardContent>
                </Card>
              </Link>
            );
          })}
        </div>
      </div>

      {/* Collections & Recent Research */}
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle>Permitted Collections</CardTitle>
              <CardDescription>Pre-filtered retrieval scope for your role</CardDescription>
            </div>
            <Link href="/documents">
              <Button variant="ghost" size="sm">
                Manage
              </Button>
            </Link>
          </CardHeader>
          <CardContent className="space-y-3">
            {(collections ?? PREVIEW_COLLECTIONS).map((col) => (
              <div
                key={col.id}
                className="flex items-center justify-between rounded-md border bg-background/50 px-3 py-2.5"
              >
                <div>
                  <div className="text-sm font-medium">{col.name}</div>
                  <div className="text-xs text-muted-foreground">
                    {"documentCount" in col ? `${col.documentCount} documents` : col.description}
                  </div>
                </div>
                <Badge variant={col.visibility === "restricted" ? "restricted" : "secondary"}>
                  {col.visibility === "restricted" ? "Restricted" : "Org-wide"}
                </Badge>
              </div>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle>Recent Research Runs</CardTitle>
              <CardDescription>Autonomous multi-document investigations</CardDescription>
            </div>
            <Link href="/research">
              <Button variant="ghost" size="sm">
                Open Lab
              </Button>
            </Link>
          </CardHeader>
          <CardContent className="space-y-3">
            {(jobs ?? PREVIEW_RESEARCH_JOBS).slice(0, 4).map((job) => (
              <div key={job.id} className="rounded-md border bg-background/50 p-3">
                <div className="flex items-center justify-between gap-2">
                  <span className="flex items-center gap-2 text-sm font-medium">
                    <FileCheck2 className="h-4 w-4 text-primary" />
                    {job.title}
                  </span>
                  <Badge variant={job.status === "completed" ? "default" : "warning"}>
                    {job.status}
                  </Badge>
                </div>
                <div className="mt-1.5 flex items-center justify-between text-xs text-muted-foreground">
                  <span>
                    {"collections" in job
                      ? job.collections.join(" · ")
                      : `${job.findings.length} findings`}
                  </span>
                  <span className="font-mono">{job.progress}%</span>
                </div>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
