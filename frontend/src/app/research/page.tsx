"use client";

import React, { useState } from "react";
import { CheckCircle2, Clock, Download, FlaskConical, Play } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Textarea } from "@/components/ui/textarea";
import { PREVIEW_RESEARCH_JOBS } from "@/lib/mock-data";
import { cn } from "@/lib/utils";

export default function ResearchPage() {
  const [selectedJob, setSelectedJob] = useState(PREVIEW_RESEARCH_JOBS[0]);
  const [brief, setBrief] = useState("");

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
        <Button variant="outline">
          <Download className="h-4 w-4" />
          Export Markdown
        </Button>
      </div>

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
        <CardContent className="space-y-3">
          <Textarea
            value={brief}
            onChange={(e) => setBrief(e.target.value)}
            placeholder="e.g. Compare our SOC2 key rotation standards across Engineering RFCs and Legal Vendor DPAs, highlighting policy discrepancies..."
          />
          <div className="flex items-center justify-between">
            <span className="font-mono text-xs text-muted-foreground">
              Graph: Plan → Gather → Gap Check → Synthesize
            </span>
            <Button>
              <Play className="h-4 w-4" />
              Launch Research Job
            </Button>
          </div>
        </CardContent>
      </Card>

      {/* Jobs + Detail */}
      <div className="grid gap-4 lg:grid-cols-12">
        <div className="space-y-3 lg:col-span-4">
          {PREVIEW_RESEARCH_JOBS.map((job) => (
            <button
              key={job.id}
              type="button"
              onClick={() => setSelectedJob(job)}
              className={cn(
                "w-full rounded-lg border bg-card p-4 text-left transition-colors",
                selectedJob.id === job.id ? "border-primary bg-primary/5" : "hover:bg-muted/40",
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
              <CardTitle>{selectedJob.title}</CardTitle>
              <Badge variant="secondary">{selectedJob.collections.join(" · ")}</Badge>
            </div>
            <CardDescription>{selectedJob.summary}</CardDescription>
          </CardHeader>
          <CardContent className="space-y-5">
            {/* Stage Pipeline */}
            <div className="grid gap-2 sm:grid-cols-4">
              {selectedJob.stages.map((stage) => (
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

            {/* Findings */}
            <div className="space-y-2.5">
              <div className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                Verified Findings
              </div>
              {selectedJob.findings.length > 0 ? (
                selectedJob.findings.map((finding, idx) => (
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
    </div>
  );
}
