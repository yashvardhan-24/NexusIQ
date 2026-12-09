"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { AlertTriangle, CheckCircle2, Clock, Download, FlaskConical, Play } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Textarea } from "@/components/ui/textarea";
import { AuthSession, getStoredSession, SESSION_CHANGE_EVENT } from "@/lib/auth";
import { CollectionApiItem, fetchCollections } from "@/lib/documents";
import { PREVIEW_RESEARCH_JOBS } from "@/lib/mock-data";
import {
  createResearchJob,
  exportResearchMarkdown,
  fetchResearchJobs,
  ResearchJobApi,
} from "@/lib/research";
import { cn } from "@/lib/utils";

function stageStatesFor(status: string, progress: number) {
  const stages = [
    { label: "Query Planning", threshold: 25 },
    { label: "Parallel Retrieval", threshold: 50 },
    { label: "Conflict & Gap Analysis", threshold: 75 },
    { label: "Report Synthesis", threshold: 90 },
  ];
  return stages.map((stage) => {
    if (status === "completed" || progress >= 100) return { label: stage.label, state: "done" };
    if (progress >= stage.threshold) return { label: stage.label, state: "active" };
    return { label: stage.label, state: "pending" };
  });
}

export default function ResearchPage() {
  const [session, setSession] = useState<AuthSession | null>(null);
  const [collections, setCollections] = useState<CollectionApiItem[]>([]);
  const [selectedColIds, setSelectedColIds] = useState<string[]>([]);
  const [liveJobs, setLiveJobs] = useState<ResearchJobApi[] | null>(null);
  const [selectedLiveJob, setSelectedLiveJob] = useState<ResearchJobApi | null>(null);
  const [selectedPreviewJob, setSelectedPreviewJob] = useState(PREVIEW_RESEARCH_JOBS[0]);
  const [brief, setBrief] = useState("");
  const [includeWebSearch, setIncludeWebSearch] = useState(false);
  const [launching, setLaunching] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const sync = () => setSession(getStoredSession());
    sync();
    window.addEventListener(SESSION_CHANGE_EVENT, sync);
    return () => window.removeEventListener(SESSION_CHANGE_EVENT, sync);
  }, []);

  useEffect(() => {
    if (!session) {
      setLiveJobs(null);
      setSelectedLiveJob(null);
      setCollections([]);
      return;
    }
    setError(null);
    Promise.all([fetchCollections(session.access_token), fetchResearchJobs(session.access_token)])
      .then(([cols, jobs]) => {
        setCollections(cols);
        setSelectedColIds(cols.map((c) => c.id));
        setLiveJobs(jobs);
        setSelectedLiveJob(jobs[0] ?? null);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load Research AI."));
  }, [session]);

  useEffect(() => {
    if (!session || !liveJobs) return;
    const hasInFlight = liveJobs.some((j) => j.status !== "completed" && j.status !== "failed");
    if (!hasInFlight) return;
    const timer = setInterval(() => {
      fetchResearchJobs(session.access_token)
        .then((jobs) => {
          setLiveJobs(jobs);
          setSelectedLiveJob((prev) =>
            prev ? (jobs.find((item) => item.id === prev.id) ?? jobs[0] ?? null) : (jobs[0] ?? null),
          );
        })
        .catch(() => {});
    }, 2500);
    return () => clearInterval(timer);
  }, [session, liveJobs]);

  const handleLaunch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!session || !brief.trim() || launching) return;
    setError(null);
    setLaunching(true);
    try {
      const created = await createResearchJob(session.access_token, {
        query: brief.trim(),
        collection_ids: selectedColIds,
        include_web_search: includeWebSearch,
      });
      setLiveJobs((prev) => (prev ? [created, ...prev] : [created]));
      setSelectedLiveJob(created);
      setBrief("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to launch research job.");
    } finally {
      setLaunching(false);
    }
  };

  const handleExport = async () => {
    if (!session || !selectedLiveJob) return;
    try {
      const md = await exportResearchMarkdown(session.access_token, selectedLiveJob.id);
      const blob = new Blob([md], { type: "text/markdown;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `research-${selectedLiveJob.id}.md`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Export failed.");
    }
  };

  const toggleCollection = (id: string) => {
    setSelectedColIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id],
    );
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Research AI</h1>
          <p className="text-sm text-muted-foreground">
            Multi-step LangGraph research planner, cross-document conflict analysis, and report
            synthesis.
          </p>
        </div>
        <div className="flex items-center gap-2">
          {session && selectedLiveJob && (
            <Button variant="outline" onClick={handleExport}>
              <Download className="h-4 w-4" />
              Export Markdown
            </Button>
          )}
          {!session && (
            <Link href="/login">
              <Button variant="outline">Sign in for live Research</Button>
            </Link>
          )}
        </div>
      </div>

      {error && (
        <div className="rounded-md border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-400">
          {error}
        </div>
      )}

      {/* Research Brief Composer */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <FlaskConical className="h-4 w-4 text-primary" />
            New Research Investigation
          </CardTitle>
          <CardDescription>
            Decompose a multi-part question into sub-queries across authorized collections.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleLaunch} className="space-y-3">
            {session && collections.length > 0 && (
              <div className="flex flex-wrap gap-1.5">
                {collections.map((col) => {
                  const active = selectedColIds.includes(col.id);
                  return (
                    <button
                      key={col.id}
                      type="button"
                      onClick={() => toggleCollection(col.id)}
                      className={cn(
                        "rounded-full border px-2.5 py-1 text-xs transition-colors",
                        active
                          ? "border-primary bg-primary/15 text-primary"
                          : "border-border text-muted-foreground hover:bg-muted",
                      )}
                    >
                      {col.name}
                    </button>
                  );
                })}
              </div>
            )}
            <Textarea
              value={brief}
              onChange={(e) => setBrief(e.target.value)}
              placeholder="e.g. Compare our SOC2 key rotation standards across Engineering RFCs and Legal Vendor DPAs, highlighting policy discrepancies..."
              required={Boolean(session)}
            />
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-4">
                <span className="font-mono text-xs text-muted-foreground">
                  Graph: Plan → Gather → Gap Check → Synthesize
                </span>
                {session && (
                  <label className="flex items-center gap-1.5 text-xs text-muted-foreground">
                    <input
                      type="checkbox"
                      checked={includeWebSearch}
                      onChange={(e) => setIncludeWebSearch(e.target.checked)}
                    />
                    Include DuckDuckGo Web Search
                  </label>
                )}
              </div>
              <Button type="submit" disabled={!session || launching}>
                <Play className="h-4 w-4" />
                {launching ? "Running Research..." : "Launch Research Job"}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {/* Live Jobs vs Preview Jobs */}
      {session ? (
        <div className="grid gap-4 lg:grid-cols-12">
          <div className="space-y-3 lg:col-span-4">
            {(liveJobs ?? []).length === 0 ? (
              <Card>
                <CardContent className="pt-5 text-sm text-muted-foreground">
                  No research jobs yet. Launch your first investigation above.
                </CardContent>
              </Card>
            ) : (
              (liveJobs ?? []).map((job) => (
                <button
                  key={job.id}
                  type="button"
                  onClick={() => setSelectedLiveJob(job)}
                  className={cn(
                    "w-full rounded-lg border bg-card p-4 text-left transition-colors",
                    selectedLiveJob?.id === job.id
                      ? "border-primary bg-primary/5"
                      : "hover:bg-muted/40",
                  )}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate text-sm font-semibold">{job.title}</span>
                    <Badge
                      variant={
                        job.status === "completed"
                          ? "default"
                          : job.status === "failed"
                            ? "destructive"
                            : "warning"
                      }
                    >
                      {job.status}
                    </Badge>
                  </div>
                  <div className="mt-2 font-mono text-xs text-muted-foreground">
                    {job.findings.length} findings · {job.progress}%
                  </div>
                </button>
              ))
            )}
          </div>

          <Card className="lg:col-span-8">
            {selectedLiveJob ? (
              <>
                <CardHeader>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <CardTitle>{selectedLiveJob.title}</CardTitle>
                    <Badge>{selectedLiveJob.status}</Badge>
                  </div>
                  <CardDescription>{selectedLiveJob.query}</CardDescription>
                </CardHeader>
                <CardContent className="space-y-5">
                  <div className="grid gap-2 sm:grid-cols-4">
                    {stageStatesFor(selectedLiveJob.status, selectedLiveJob.progress).map(
                      (stage) => (
                        <div
                          key={stage.label}
                          className="rounded-md border bg-background/50 p-2.5 text-xs"
                        >
                          <div className="flex items-center gap-1.5 font-medium">
                            {stage.state === "done" ? (
                              <CheckCircle2 className="h-3.5 w-3.5 text-primary" />
                            ) : (
                              <Clock className="h-3.5 w-3.5 text-amber-400" />
                            )}
                            {stage.label}
                          </div>
                        </div>
                      ),
                    )}
                  </div>

                  {selectedLiveJob.conflicts.length > 0 && (
                    <div className="space-y-2">
                      <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-amber-400">
                        <AlertTriangle className="h-3.5 w-3.5" />
                        Gaps & Potential Conflicts
                      </div>
                      {selectedLiveJob.conflicts.map((conflict, idx) => (
                        <div
                          key={idx}
                          className="rounded-md border border-amber-500/30 bg-amber-500/10 p-2.5 text-xs"
                        >
                          {conflict}
                        </div>
                      ))}
                    </div>
                  )}

                  <div className="space-y-2.5">
                    <div className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                      Verified Findings
                    </div>
                    {selectedLiveJob.findings.map((finding, idx) => (
                      <div key={idx} className="rounded-md border bg-background/60 p-3 text-sm">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-medium">{finding.claim}</span>
                          <Badge>{finding.confidence}</Badge>
                        </div>
                        <div className="mt-1 font-mono text-xs text-muted-foreground">
                          [{finding.citation_index}] {finding.source}
                        </div>
                      </div>
                    ))}
                  </div>

                  {selectedLiveJob.report_markdown && (
                    <div className="space-y-2">
                      <div className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                        Synthesized Markdown Report
                      </div>
                      <pre className="max-h-72 overflow-y-auto whitespace-pre-wrap rounded-md border bg-background/80 p-3 font-mono text-xs">
                        {selectedLiveJob.report_markdown}
                      </pre>
                    </div>
                  )}
                </CardContent>
              </>
            ) : (
              <CardContent className="pt-6 text-sm text-muted-foreground">
                Select a research job to inspect stages, findings, and the synthesized report.
              </CardContent>
            )}
          </Card>
        </div>
      ) : (
        <div className="grid gap-4 lg:grid-cols-12">
          <div className="space-y-3 lg:col-span-4">
            {PREVIEW_RESEARCH_JOBS.map((job) => (
              <button
                key={job.id}
                type="button"
                onClick={() => setSelectedPreviewJob(job)}
                className={cn(
                  "w-full rounded-lg border bg-card p-4 text-left transition-colors",
                  selectedPreviewJob.id === job.id
                    ? "border-primary bg-primary/5"
                    : "hover:bg-muted/40",
                )}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-semibold">{job.title}</span>
                  <Badge variant={job.status === "completed" ? "default" : "warning"}>
                    {job.status}
                  </Badge>
                </div>
                <div className="mt-2 font-mono text-xs text-muted-foreground">{job.updatedAt}</div>
              </button>
            ))}
          </div>

          <Card className="lg:col-span-8">
            <CardHeader>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <CardTitle>{selectedPreviewJob.title}</CardTitle>
                <Badge variant="secondary">{selectedPreviewJob.collections.join(" · ")}</Badge>
              </div>
              <CardDescription>{selectedPreviewJob.summary}</CardDescription>
            </CardHeader>
            <CardContent className="space-y-5">
              <div className="grid gap-2 sm:grid-cols-4">
                {selectedPreviewJob.stages.map((stage) => (
                  <div key={stage.label} className="rounded-md border bg-background/50 p-2.5 text-xs">
                    <div className="flex items-center gap-1.5 font-medium">
                      {stage.state === "done" ? (
                        <CheckCircle2 className="h-3.5 w-3.5 text-primary" />
                      ) : (
                        <Clock className="h-3.5 w-3.5 text-amber-400" />
                      )}
                      {stage.label}
                    </div>
                  </div>
                ))}
              </div>

              <div className="space-y-2.5">
                <div className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                  Verified Findings
                </div>
                {selectedPreviewJob.findings.length > 0 ? (
                  selectedPreviewJob.findings.map((finding, idx) => (
                    <div key={idx} className="rounded-md border bg-background/60 p-3 text-sm">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-medium">{finding.claim}</span>
                        <Badge>{finding.confidence}</Badge>
                      </div>
                      <div className="mt-1 font-mono text-xs text-muted-foreground">
                        Source: {finding.source}
                      </div>
                    </div>
                  ))
                ) : (
                  <p className="text-sm text-muted-foreground">
                    Report synthesis is currently in progress.
                  </p>
                )}
              </div>
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
