"use client";

import React, { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import {
  BookOpen,
  Check,
  FileText,
  Lock,
  Plus,
  Send,
  Sparkles,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  Citation,
  ConversationMessage,
  PREVIEW_CITATIONS,
  PREVIEW_COLLECTIONS,
  PREVIEW_CONVERSATION,
} from "@/lib/mock-data";
import { cn } from "@/lib/utils";

function KnowledgeWorkspaceInner() {
  const searchParams = useSearchParams();
  const initialQuery = searchParams.get("q") ?? "";

  const [messages, setMessages] = useState<ConversationMessage[]>(PREVIEW_CONVERSATION);
  const [selectedCollections, setSelectedCollections] = useState<string[]>([
    "col-hr",
    "col-eng",
  ]);
  const [activeCitation, setActiveCitation] = useState<Citation | null>(PREVIEW_CITATIONS[0]);
  const [prompt, setPrompt] = useState(initialQuery);

  const toggleCollection = (id: string) => {
    setSelectedCollections((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id],
    );
  };

  const handleSend = (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = prompt.trim();
    if (!trimmed) return;

    const userMsg: ConversationMessage = {
      id: `u-${Date.now()}`,
      role: "user",
      content: trimmed,
      timestamp: "Just now",
    };

    const previewReply: ConversationMessage = {
      id: `a-${Date.now()}`,
      role: "assistant",
      content:
        "M2 UI Preview: Your query was scoped to the selected collections. Live hybrid retrieval (pgvector + FTS), reranking, and LLM streaming will connect in Milestone M5 [1].",
      timestamp: "Just now",
      citations: [PREVIEW_CITATIONS[0]],
    };

    setMessages((prev) => [...prev, userMsg, previewReply]);
    setActiveCitation(PREVIEW_CITATIONS[0]);
    setPrompt("");
  };

  return (
    <div className="grid h-[calc(100vh-7.5rem)] gap-4 lg:grid-cols-12">
      {/* Left Rail: Collections & Threads */}
      <Card className="flex flex-col overflow-hidden lg:col-span-3">
        <CardHeader className="border-b py-3.5">
          <div className="flex items-center justify-between">
            <CardTitle className="text-sm">Retrieval Scope</CardTitle>
            <Button variant="ghost" size="sm" onClick={() => setMessages(PREVIEW_CONVERSATION)}>
              <Plus className="h-3.5 w-3.5" />
              New Chat
            </Button>
          </div>
        </CardHeader>
        <CardContent className="flex-1 space-y-4 overflow-y-auto pt-4">
          <div className="space-y-2">
            <div className="text-xs font-medium uppercase tracking-wider text-muted-foreground">
              Authorized Collections
            </div>
            {PREVIEW_COLLECTIONS.map((col) => {
              const checked = selectedCollections.includes(col.id);
              return (
                <button
                  key={col.id}
                  type="button"
                  onClick={() => toggleCollection(col.id)}
                  className={cn(
                    "flex w-full items-start justify-between rounded-md border p-2.5 text-left text-xs transition-colors",
                    checked ? "border-primary/50 bg-primary/10" : "hover:bg-muted/60",
                  )}
                >
                  <div className="space-y-0.5 pr-2">
                    <div className="flex items-center gap-1.5 font-medium text-foreground">
                      {col.visibility === "restricted" && (
                        <Lock className="h-3 w-3 text-violet-400" />
                      )}
                      {col.name}
                    </div>
                    <div className="text-muted-foreground">{col.documentCount} docs</div>
                  </div>
                  <span
                    className={cn(
                      "mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded border",
                      checked ? "border-primary bg-primary text-primary-foreground" : "border-border",
                    )}
                  >
                    {checked && <Check className="h-3 w-3" />}
                  </span>
                </button>
              );
            })}
          </div>
        </CardContent>
      </Card>

      {/* Center: Grounded Q&A Stream */}
      <Card className="flex flex-col overflow-hidden lg:col-span-5">
        <CardHeader className="border-b py-3.5">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-primary" />
              <CardTitle className="text-sm">Knowledge AI</CardTitle>
            </div>
            <Badge variant="secondary">{selectedCollections.length} collections scoped</Badge>
          </div>
        </CardHeader>
        <CardContent className="flex-1 space-y-4 overflow-y-auto pt-4">
          {messages.map((msg) => (
            <div
              key={msg.id}
              className={cn(
                "rounded-lg border p-3.5 text-sm",
                msg.role === "user"
                  ? "ml-8 border-primary/30 bg-primary/10"
                  : "mr-4 bg-background/60",
              )}
            >
              <div className="mb-1 flex items-center justify-between text-[11px] text-muted-foreground">
                <span className="font-semibold uppercase tracking-wide">
                  {msg.role === "user" ? "You" : "NexusIQ"}
                </span>
                <span className="font-mono">{msg.timestamp}</span>
              </div>
              <p className="leading-relaxed text-foreground">{msg.content}</p>
              {msg.citations && msg.citations.length > 0 && (
                <div className="mt-3 flex flex-wrap gap-1.5 border-t pt-2.5">
                  {msg.citations.map((cit) => (
                    <button
                      key={cit.index}
                      type="button"
                      onClick={() => setActiveCitation(cit)}
                      className={cn(
                        "inline-flex items-center gap-1 rounded border px-2 py-0.5 font-mono text-xs transition-colors",
                        activeCitation?.index === cit.index
                          ? "border-primary bg-primary/15 text-primary"
                          : "border-border bg-card hover:bg-muted",
                      )}
                    >
                      [{cit.index}] {cit.documentTitle} · p.{cit.pageNumber}
                    </button>
                  ))}
                </div>
              )}
            </div>
          ))}
        </CardContent>
        <form onSubmit={handleSend} className="flex gap-2 border-t p-3">
          <Input
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder="Ask a question across permitted documents..."
          />
          <Button type="submit" size="icon" aria-label="Send query">
            <Send className="h-4 w-4" />
          </Button>
        </form>
      </Card>

      {/* Right Drawer: Citation & Document Inspector */}
      <Card className="flex flex-col overflow-hidden lg:col-span-4">
        <CardHeader className="border-b py-3.5">
          <div className="flex items-center gap-2">
            <BookOpen className="h-4 w-4 text-sky-400" />
            <CardTitle className="text-sm">Citation Inspector</CardTitle>
          </div>
        </CardHeader>
        <CardContent className="flex-1 overflow-y-auto pt-4">
          {activeCitation ? (
            <div className="space-y-4">
              <div className="rounded-md border bg-background/60 p-3">
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <FileText className="h-4 w-4 shrink-0 text-primary" />
                    <span className="text-sm font-semibold">{activeCitation.documentTitle}</span>
                  </div>
                  <Badge>Score {(activeCitation.score * 100).toFixed(0)}%</Badge>
                </div>
                <div className="mt-2 flex flex-wrap gap-2 font-mono text-xs text-muted-foreground">
                  <span>Collection: {activeCitation.collection}</span>
                  <span>·</span>
                  <span>Page {activeCitation.pageNumber}</span>
                </div>
                <div className="mt-1 text-xs text-muted-foreground">
                  Section: {activeCitation.sectionTitle}
                </div>
              </div>

              <div className="space-y-1.5">
                <div className="text-xs font-medium uppercase tracking-wider text-muted-foreground">
                  Retrieved Source Excerpt
                </div>
                <blockquote className="rounded-md border-l-2 border-primary bg-primary/5 p-3 text-sm leading-relaxed">
                  “{activeCitation.excerpt}”
                </blockquote>
              </div>
            </div>
          ) : (
            <p className="text-sm text-muted-foreground">
              Select any numbered citation in the response to inspect its source page and excerpt.
            </p>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

export default function KnowledgePage() {
  return (
    <Suspense fallback={<div className="text-sm text-muted-foreground">Loading Knowledge AI...</div>}>
      <KnowledgeWorkspaceInner />
    </Suspense>
  );
}
