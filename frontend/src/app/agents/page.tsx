"use client";

import React, { useState } from "react";
import { Bot, Play, Terminal, Wrench } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { PREVIEW_AGENTS } from "@/lib/mock-data";
import { cn } from "@/lib/utils";

const TRACE_STEPS = [
  { step: "1. load_scope", detail: "Resolved 2 permitted collections for role=analyst", ms: "14ms" },
  { step: "2. knowledge_search", detail: "Retrieved 12 chunks -> reranked top 4", ms: "312ms" },
  { step: "3. structured_extract", detail: "Extracted 3 compliance checklist items", ms: "680ms" },
  { step: "4. citation_verify", detail: "Verified 100% of claims against chunk IDs", ms: "42ms" },
];

export default function AgentsPage() {
  const [selectedAgent, setSelectedAgent] = useState(PREVIEW_AGENTS[0]);

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Agent Studio</h1>
          <p className="text-sm text-muted-foreground">
            Build declarative LangGraph agents, bind sandboxed tools, and inspect execution traces.
          </p>
        </div>
        <Button>
          <Bot className="h-4 w-4" />
          New Agent
        </Button>
      </div>

      <div className="grid gap-4 lg:grid-cols-12">
        {/* Agent Catalog */}
        <div className="space-y-3 lg:col-span-5">
          {PREVIEW_AGENTS.map((agent) => (
            <button
              key={agent.id}
              type="button"
              onClick={() => setSelectedAgent(agent)}
              className={cn(
                "w-full rounded-lg border bg-card p-4 text-left transition-colors",
                selectedAgent.id === agent.id ? "border-primary bg-primary/5" : "hover:bg-muted/40",
              )}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold">{agent.name}</span>
                <Badge variant={agent.status === "active" ? "default" : "secondary"}>
                  {agent.status}
                </Badge>
              </div>
              <p className="mt-1 text-xs text-muted-foreground">{agent.role}</p>
              <div className="mt-3 flex items-center justify-between font-mono text-[11px] text-muted-foreground">
                <span>Last run: {agent.lastRun}</span>
                <span>Success: {agent.successRate}</span>
              </div>
            </button>
          ))}
        </div>

        {/* Agent Inspector & Execution Trace */}
        <Card className="lg:col-span-7">
          <CardHeader className="flex flex-row items-start justify-between gap-2">
            <div>
              <CardTitle>{selectedAgent.name}</CardTitle>
              <CardDescription>{selectedAgent.role}</CardDescription>
            </div>
            <Button size="sm">
              <Play className="h-3.5 w-3.5" />
              Run Agent
            </Button>
          </CardHeader>
          <CardContent className="space-y-5">
            <div>
              <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                <Wrench className="h-3.5 w-3.5" />
                Bound Tools
              </div>
              <div className="flex flex-wrap gap-1.5">
                {selectedAgent.tools.map((tool) => (
                  <Badge key={tool} variant="info" className="font-mono">
                    {tool}
                  </Badge>
                ))}
              </div>
            </div>

            <div>
              <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                <Terminal className="h-3.5 w-3.5" />
                Latest Execution Trace
              </div>
              <div className="space-y-2 rounded-md border bg-background/60 p-3 font-mono text-xs">
                {TRACE_STEPS.map((item) => (
                  <div
                    key={item.step}
                    className="flex items-start justify-between gap-4 border-b border-border/50 pb-2 last:border-0 last:pb-0"
                  >
                    <div>
                      <div className="font-semibold text-primary">{item.step}</div>
                      <div className="text-muted-foreground">{item.detail}</div>
                    </div>
                    <span className="shrink-0 text-muted-foreground">{item.ms}</span>
                  </div>
                ))}
              </div>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
