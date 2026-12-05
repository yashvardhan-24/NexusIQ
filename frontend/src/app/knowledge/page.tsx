"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { BookOpen, Check, FileText, Lock, MessageSquare, Plus, Send, Sparkles } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { AuthSession, getStoredSession, SESSION_CHANGE_EVENT } from "@/lib/auth";
import { CollectionApiItem, fetchCollections } from "@/lib/documents";
import {
  ApiCitation,
  ApiConversationSummary,
  fetchConversationDetail,
  fetchConversations,
  streamKnowledgeAsk,
} from "@/lib/knowledge";
import {
  Citation,
  ConversationMessage,
  PREVIEW_CITATIONS,
  PREVIEW_COLLECTIONS,
  PREVIEW_CONVERSATION,
} from "@/lib/mock-data";
import { cn } from "@/lib/utils";

function mapApiCitation(cit: ApiCitation): Citation {
  return {
    index: cit.index,
    documentTitle: cit.document_title,
    collection: cit.collection_name,
    pageNumber: cit.page_number,
    sectionTitle: cit.section_title,
    score: cit.score,
    excerpt: cit.excerpt,
  };
}

function KnowledgeWorkspaceInner() {
  const searchParams = useSearchParams();
  const initialQuery = searchParams.get("q") ?? "";

  const [session, setSession] = useState<AuthSession | null>(null);
  const [liveCollections, setLiveCollections] = useState<CollectionApiItem[] | null>(null);
  const [conversations, setConversations] = useState<ApiConversationSummary[]>([]);
  const [activeConversationId, setActiveConversationId] = useState<string | null>(null);

  const [messages, setMessages] = useState<ConversationMessage[]>(PREVIEW_CONVERSATION);
  const [selectedCollections, setSelectedCollections] = useState<string[]>(["col-hr", "col-eng"]);
  const [activeCitation, setActiveCitation] = useState<Citation | null>(PREVIEW_CITATIONS[0]);
  const [prompt, setPrompt] = useState(initialQuery);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const sync = () => setSession(getStoredSession());
    sync();
    window.addEventListener(SESSION_CHANGE_EVENT, sync);
    return () => window.removeEventListener(SESSION_CHANGE_EVENT, sync);
  }, []);

  useEffect(() => {
    if (!session) {
      setLiveCollections(null);
      setConversations([]);
      setActiveConversationId(null);
      setMessages(PREVIEW_CONVERSATION);
      setSelectedCollections(["col-hr", "col-eng"]);
      setActiveCitation(PREVIEW_CITATIONS[0]);
      return;
    }

    setError(null);
    Promise.all([fetchCollections(session.access_token), fetchConversations(session.access_token)])
      .then(([cols, convs]) => {
        setLiveCollections(cols);
        setSelectedCollections(cols.map((c) => c.id));
        setConversations(convs);
        setMessages([]);
        setActiveCitation(null);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load Knowledge AI."));
  }, [session]);

  const toggleCollection = (id: string) => {
    setSelectedCollections((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id],
    );
  };

  const handleLoadConversation = async (convId: string) => {
    if (!session) return;
    setError(null);
    try {
      const detail = await fetchConversationDetail(session.access_token, convId);
      setActiveConversationId(convId);
      const mapped: ConversationMessage[] = detail.messages.map((m) => ({
        id: m.id,
        role: m.role,
        content: m.content,
        timestamp: new Date(m.created_at).toLocaleTimeString([], {
          hour: "2-digit",
          minute: "2-digit",
        }),
        citations: m.citations.map(mapApiCitation),
      }));
      setMessages(mapped);
      const lastWithCits = [...mapped].reverse().find((m) => m.citations && m.citations.length > 0);
      setActiveCitation(lastWithCits?.citations?.[0] ?? null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load conversation.");
    }
  };

  const handleNewChat = () => {
    setActiveConversationId(null);
    setMessages(session ? [] : PREVIEW_CONVERSATION);
    setActiveCitation(session ? null : PREVIEW_CITATIONS[0]);
  };

  const handleSend = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = prompt.trim();
    if (!trimmed || sending) return;

    if (!session) {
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
          "Preview Mode: Sign in to query your organization's indexed documents with live hybrid retrieval, reranking, and verifiable page citations [1].",
        timestamp: "Just now",
        citations: [PREVIEW_CITATIONS[0]],
      };
      setMessages((prev) => [...prev, userMsg, previewReply]);
      setActiveCitation(PREVIEW_CITATIONS[0]);
      setPrompt("");
      return;
    }

    setError(null);
    setSending(true);
    const userMsgId = `u-${Date.now()}`;
    const assistantMsgId = `a-${Date.now()}`;

    setMessages((prev) => [
      ...prev,
      { id: userMsgId, role: "user", content: trimmed, timestamp: "Just now" },
      { id: assistantMsgId, role: "assistant", content: "", timestamp: "Streaming...", citations: [] },
    ]);
    setPrompt("");

    try {
      await streamKnowledgeAsk(
        session.access_token,
        {
          query: trimmed,
          conversation_id: activeConversationId,
          collection_ids: selectedCollections,
          top_k: 5,
        },
        {
          onCitations: (data) => {
            setActiveConversationId(data.conversation_id);
            const mappedCits = data.citations.map(mapApiCitation);
            setMessages((prev) =>
              prev.map((m) => (m.id === assistantMsgId ? { ...m, citations: mappedCits } : m)),
            );
            if (mappedCits.length > 0) setActiveCitation(mappedCits[0]);
          },
          onToken: (token) => {
            setMessages((prev) =>
              prev.map((m) => (m.id === assistantMsgId ? { ...m, content: m.content + token } : m)),
            );
          },
          onDone: (data) => {
            setActiveConversationId(data.conversation_id);
            setMessages((prev) =>
              prev.map((m) => (m.id === assistantMsgId ? { ...m, timestamp: "Just now" } : m)),
            );
            fetchConversations(session.access_token).then(setConversations).catch(() => {});
          },
        },
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to query Knowledge AI.");
    } finally {
      setSending(false);
    }
  };

  const collectionsToRender = liveCollections ?? PREVIEW_COLLECTIONS;

  return (
    <div className="grid h-[calc(100vh-7.5rem)] gap-4 lg:grid-cols-12">
      {/* Left Rail: Collections & Threads */}
      <Card className="flex flex-col overflow-hidden lg:col-span-3">
        <CardHeader className="border-b py-3.5">
          <div className="flex items-center justify-between">
            <CardTitle className="text-sm">Retrieval Scope</CardTitle>
            <Button variant="ghost" size="sm" onClick={handleNewChat}>
              <Plus className="h-3.5 w-3.5" />
              New Chat
            </Button>
          </div>
        </CardHeader>
        <CardContent className="flex-1 space-y-5 overflow-y-auto pt-4">
          <div className="space-y-2">
            <div className="text-xs font-medium uppercase tracking-wider text-muted-foreground">
              Authorized Collections
            </div>
            {collectionsToRender.map((col) => {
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
                    {"documentCount" in col && (
                      <div className="text-muted-foreground">{col.documentCount} docs</div>
                    )}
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

          {session && (
            <div className="space-y-2 border-t pt-4">
              <div className="text-xs font-medium uppercase tracking-wider text-muted-foreground">
                Recent Conversations
              </div>
              {conversations.length === 0 ? (
                <p className="text-xs text-muted-foreground">No saved threads yet.</p>
              ) : (
                conversations.map((conv) => (
                  <button
                    key={conv.id}
                    type="button"
                    onClick={() => handleLoadConversation(conv.id)}
                    className={cn(
                      "flex w-full items-center gap-2 rounded-md border px-2.5 py-2 text-left text-xs transition-colors",
                      activeConversationId === conv.id
                        ? "border-primary/50 bg-primary/10 text-foreground"
                        : "text-muted-foreground hover:bg-muted/50 hover:text-foreground",
                    )}
                  >
                    <MessageSquare className="h-3.5 w-3.5 shrink-0" />
                    <span className="truncate">{conv.title}</span>
                  </button>
                ))
              )}
            </div>
          )}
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
            <div className="flex items-center gap-2">
              <Badge variant="secondary">{selectedCollections.length} collections scoped</Badge>
              {!session && (
                <Link href="/login">
                  <Badge variant="info">Sign in for live RAG</Badge>
                </Link>
              )}
            </div>
          </div>
        </CardHeader>
        <CardContent className="flex-1 space-y-4 overflow-y-auto pt-4">
          {error && (
            <div className="rounded-md border border-rose-500/40 bg-rose-500/10 p-2.5 text-xs text-rose-400">
              {error}
            </div>
          )}

          {messages.length === 0 ? (
            <div className="flex h-full flex-col items-center justify-center text-center text-sm text-muted-foreground">
              <Sparkles className="mb-2 h-6 w-6 text-primary/70" />
              Ask any question across your selected authorized collections.
            </div>
          ) : (
            messages.map((msg) => (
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
                <p className="whitespace-pre-wrap leading-relaxed text-foreground">{msg.content}</p>
                {msg.citations && msg.citations.length > 0 && (
                  <div className="mt-3 flex flex-wrap gap-1.5 border-t pt-2.5">
                    {msg.citations.map((cit) => (
                      <button
                        key={cit.index}
                        type="button"
                        onClick={() => setActiveCitation(cit)}
                        className={cn(
                          "inline-flex items-center gap-1 rounded border px-2 py-0.5 font-mono text-xs transition-colors",
                          activeCitation?.index === cit.index &&
                            activeCitation?.documentTitle === cit.documentTitle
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
            ))
          )}
        </CardContent>
        <form onSubmit={handleSend} className="flex gap-2 border-t p-3">
          <Input
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder="Ask a question across permitted documents..."
            disabled={sending}
          />
          <Button type="submit" size="icon" aria-label="Send query" disabled={sending}>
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
