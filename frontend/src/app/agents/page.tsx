"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { Bot, Play, Plus, Terminal, Wrench } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import {
  AgentApi,
  AgentRunApi,
  AgentToolApi,
  createAgent,
  fetchAgentRuns,
  fetchAgents,
  fetchAgentTools,
  runAgent,
} from "@/lib/agents";
import { AuthSession, getStoredSession, SESSION_CHANGE_EVENT } from "@/lib/auth";
import { CollectionApiItem, fetchCollections } from "@/lib/documents";
import { PREVIEW_AGENTS } from "@/lib/mock-data";
import { cn } from "@/lib/utils";

const PREVIEW_TRACE = [
  { step: "1. load_scope", detail: "Resolved 2 permitted collections for role=analyst", ms: "14ms" },
  { step: "2. knowledge_search", detail: "Retrieved 12 chunks -> reranked top 4", ms: "312ms" },
  { step: "3. structured_extract", detail: "Extracted 3 compliance checklist items", ms: "680ms" },
  { step: "4. citation_verify", detail: "Verified 100% of claims against chunk IDs", ms: "42ms" },
];

export default function AgentsPage() {
  const [session, setSession] = useState<AuthSession | null>(null);
  const [tools, setTools] = useState<AgentToolApi[]>([]);
  const [collections, setCollections] = useState<CollectionApiItem[]>([]);
  const [liveAgents, setLiveAgents] = useState<AgentApi[] | null>(null);
  const [selectedLiveAgent, setSelectedLiveAgent] = useState<AgentApi | null>(null);
  const [runs, setRuns] = useState<AgentRunApi[]>([]);
  const [selectedPreviewAgent, setSelectedPreviewAgent] = useState(PREVIEW_AGENTS[0]);

  const [showBuilder, setShowBuilder] = useState(false);
  const [newName, setNewName] = useState("");
  const [newRole, setNewRole] = useState("");
  const [newPrompt, setNewPrompt] = useState("");
  const [newTools, setNewTools] = useState<string[]>([
    "knowledge_search",
    "structured_extract",
    "citation_verify",
  ]);
  const [newCols, setNewCols] = useState<string[]>([]);

  const [runInput, setRunInput] = useState("");
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const sync = () => setSession(getStoredSession());
    sync();
    window.addEventListener(SESSION_CHANGE_EVENT, sync);
    return () => window.removeEventListener(SESSION_CHANGE_EVENT, sync);
  }, []);

  useEffect(() => {
    if (!session) {
      setLiveAgents(null);
      setSelectedLiveAgent(null);
      setRuns([]);
      return;
    }
    setError(null);
    Promise.all([
      fetchAgents(session.access_token),
      fetchAgentTools(session.access_token),
      fetchCollections(session.access_token),
    ])
      .then(([agents, toolList, cols]) => {
        setLiveAgents(agents);
        setSelectedLiveAgent(agents[0] ?? null);
        setTools(toolList);
        setCollections(cols);
        setNewCols(cols.map((c) => c.id));
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load Agent Studio."));
  }, [session]);

  useEffect(() => {
    if (!session || !selectedLiveAgent) {
      setRuns([]);
      return;
    }
    fetchAgentRuns(session.access_token, selectedLiveAgent.id)
      .then(setRuns)
      .catch(() => {});
  }, [session, selectedLiveAgent]);

  const handleCreateAgent = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!session) return;
    setError(null);
    try {
      const created = await createAgent(session.access_token, {
        name: newName,
        role: newRole,
        system_prompt: newPrompt,
        allowed_tools: newTools,
        allowed_collection_ids: newCols,
      });
      setLiveAgents((prev) => (prev ? [created, ...prev] : [created]));
      setSelectedLiveAgent(created);
      setNewName("");
      setNewRole("");
      setNewPrompt("");
      setShowBuilder(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create agent.");
    }
  };

  const handleRunAgent = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!session || !selectedLiveAgent || !runInput.trim() || running) return;
    setError(null);
    setRunning(true);
    try {
      const run = await runAgent(session.access_token, selectedLiveAgent.id, runInput.trim());
      setRuns((prev) => [run, ...prev]);
      setRunInput("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Agent execution failed.");
    } finally {
      setRunning(false);
    }
  };

  const toggleTool = (toolName: string) => {
    setNewTools((prev) =>
      prev.includes(toolName) ? prev.filter((t) => t !== toolName) : [...prev, toolName],
    );
  };

  const latestRun = runs[0] ?? null;

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Agent Studio</h1>
          <p className="text-sm text-muted-foreground">
            Build declarative LangGraph agents, bind sandboxed tools, and inspect execution traces.
          </p>
        </div>
        {session ? (
          <Button onClick={() => setShowBuilder((prev) => !prev)}>
            <Plus className="h-4 w-4" />
            New Agent
          </Button>
        ) : (
          <Link href="/login">
            <Button variant="outline">Sign in to Build Agents</Button>
          </Link>
        )}
      </div>

      {error && (
        <div className="rounded-md border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-400">
          {error}
        </div>
      )}

      {/* Agent Builder Panel */}
      {showBuilder && session && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <Bot className="h-4 w-4 text-primary" />
              Create Enterprise Agent
            </CardTitle>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleCreateAgent} className="space-y-4">
              <div className="grid gap-3 sm:grid-cols-2">
                <Input
                  required
                  placeholder="Agent name (e.g. Policy Compliance Reviewer)"
                  value={newName}
                  onChange={(e) => setNewName(e.target.value)}
                />
                <Input
                  placeholder="Role summary"
                  value={newRole}
                  onChange={(e) => setNewRole(e.target.value)}
                />
              </div>
              <Textarea
                placeholder="System prompt instructions..."
                value={newPrompt}
                onChange={(e) => setNewPrompt(e.target.value)}
              />
              <div className="space-y-1.5">
                <div className="text-xs font-medium text-muted-foreground">Sandboxed Tools</div>
                <div className="flex flex-wrap gap-2">
                  {tools.map((tool) => {
                    const active = newTools.includes(tool.name);
                    return (
                      <button
                        key={tool.name}
                        type="button"
                        onClick={() => toggleTool(tool.name)}
                        className={cn(
                          "rounded-md border px-2.5 py-1 font-mono text-xs transition-colors",
                          active
                            ? "border-primary bg-primary/15 text-primary"
                            : "border-border text-muted-foreground",
                        )}
                      >
                        {tool.name}
                      </button>
                    );
                  })}
                </div>
              </div>
              {collections.length > 0 && (
                <div className="space-y-1.5">
                  <div className="text-xs font-medium text-muted-foreground">
                    Collection Allowlist ({newCols.length} selected)
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {collections.map((col) => {
                      const active = newCols.includes(col.id);
                      return (
                        <button
                          key={col.id}
                          type="button"
                          onClick={() =>
                            setNewCols((prev) =>
                              prev.includes(col.id)
                                ? prev.filter((id) => id !== col.id)
                                : [...prev, col.id],
                            )
                          }
                          className={cn(
                            "rounded-full border px-2.5 py-1 text-xs transition-colors",
                            active
                              ? "border-primary bg-primary/15 text-primary"
                              : "border-border text-muted-foreground",
                          )}
                        >
                          {col.name}
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}
              <Button type="submit">Save Agent</Button>
            </form>
          </CardContent>
        </Card>
      )}

      {session ? (
        <div className="grid gap-4 lg:grid-cols-12">
          <div className="space-y-3 lg:col-span-5">
            {(liveAgents ?? []).length === 0 ? (
              <Card>
                <CardContent className="pt-5 text-sm text-muted-foreground">
                  No agents created yet. Click &ldquo;New Agent&rdquo; to configure one.
                </CardContent>
              </Card>
            ) : (
              (liveAgents ?? []).map((agent) => (
                <button
                  key={agent.id}
                  type="button"
                  onClick={() => setSelectedLiveAgent(agent)}
                  className={cn(
                    "w-full rounded-lg border bg-card p-4 text-left transition-colors",
                    selectedLiveAgent?.id === agent.id
                      ? "border-primary bg-primary/5"
                      : "hover:bg-muted/40",
                  )}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold">{agent.name}</span>
                    <Badge variant={agent.status === "active" ? "default" : "secondary"}>
                      {agent.status}
                    </Badge>
                  </div>
                  <p className="mt-1 text-xs text-muted-foreground">{agent.role}</p>
                </button>
              ))
            )}
          </div>

          <Card className="lg:col-span-7">
            {selectedLiveAgent ? (
              <>
                <CardHeader>
                  <CardTitle>{selectedLiveAgent.name}</CardTitle>
                  <CardDescription>{selectedLiveAgent.role}</CardDescription>
                </CardHeader>
                <CardContent className="space-y-5">
                  <div>
                    <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                      <Wrench className="h-3.5 w-3.5" />
                      Bound Tools
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {selectedLiveAgent.allowed_tools.map((tool) => (
                        <Badge key={tool} variant="info" className="font-mono">
                          {tool}
                        </Badge>
                      ))}
                    </div>
                  </div>

                  <form onSubmit={handleRunAgent} className="flex gap-2">
                    <Input
                      required
                      value={runInput}
                      onChange={(e) => setRunInput(e.target.value)}
                      placeholder="Enter agent task input..."
                      disabled={running}
                    />
                    <Button type="submit" disabled={running}>
                      <Play className="h-3.5 w-3.5" />
                      {running ? "Running..." : "Run Agent"}
                    </Button>
                  </form>

                  {latestRun && (
                    <div className="space-y-4">
                      <div>
                        <div className="mb-2 flex items-center justify-between text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                          <span className="flex items-center gap-1.5">
                            <Terminal className="h-3.5 w-3.5" />
                            Latest Execution Trace
                          </span>
                          <span className="font-mono">{latestRun.duration_ms}ms total</span>
                        </div>
                        <div className="space-y-2 rounded-md border bg-background/60 p-3 font-mono text-xs">
                          {latestRun.trace_steps.map((item, idx) => (
                            <div
                              key={idx}
                              className="flex items-start justify-between gap-4 border-b border-border/50 pb-2 last:border-0 last:pb-0"
                            >
                              <div>
                                <div className="font-semibold text-primary">{item.step}</div>
                                <div className="text-muted-foreground">{item.detail}</div>
                              </div>
                              <span className="shrink-0 text-muted-foreground">
                                {item.duration_ms}ms
                              </span>
                            </div>
                          ))}
                        </div>
                      </div>

                      <div className="space-y-1.5">
                        <div className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                          Agent Output
                        </div>
                        <pre className="max-h-64 overflow-y-auto whitespace-pre-wrap rounded-md border bg-background/80 p-3 text-xs">
                          {latestRun.output_text}
                        </pre>
                      </div>
                    </div>
                  )}
                </CardContent>
              </>
            ) : (
              <CardContent className="pt-6 text-sm text-muted-foreground">
                Select or create an agent to execute workflows and inspect traces.
              </CardContent>
            )}
          </Card>
        </div>
      ) : (
        <div className="grid gap-4 lg:grid-cols-12">
          <div className="space-y-3 lg:col-span-5">
            {PREVIEW_AGENTS.map((agent) => (
              <button
                key={agent.id}
                type="button"
                onClick={() => setSelectedPreviewAgent(agent)}
                className={cn(
                  "w-full rounded-lg border bg-card p-4 text-left transition-colors",
                  selectedPreviewAgent.id === agent.id
                    ? "border-primary bg-primary/5"
                    : "hover:bg-muted/40",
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

          <Card className="lg:col-span-7">
            <CardHeader className="flex flex-row items-start justify-between gap-2">
              <div>
                <CardTitle>{selectedPreviewAgent.name}</CardTitle>
                <CardDescription>{selectedPreviewAgent.role}</CardDescription>
              </div>
              <Link href="/login">
                <Button size="sm">
                  <Play className="h-3.5 w-3.5" />
                  Sign In to Run
                </Button>
              </Link>
            </CardHeader>
            <CardContent className="space-y-5">
              <div>
                <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                  <Wrench className="h-3.5 w-3.5" />
                  Bound Tools
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {selectedPreviewAgent.tools.map((tool) => (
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
                  {PREVIEW_TRACE.map((item) => (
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
      )}
    </div>
  );
}
