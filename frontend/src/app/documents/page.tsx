"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { FileUp, FolderLock, FolderPlus, Globe, Search, Trash2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { AuthSession, getStoredSession, SESSION_CHANGE_EVENT } from "@/lib/auth";
import {
  CollectionApiItem,
  createCollection,
  deleteDocument,
  DocumentApiItem,
  fetchCollections,
  fetchDocuments,
  uploadDocument,
} from "@/lib/documents";
import { PREVIEW_COLLECTIONS, PREVIEW_DOCUMENTS } from "@/lib/mock-data";

export default function DocumentsPage() {
  const [filter, setFilter] = useState("");
  const [session, setSession] = useState<AuthSession | null>(null);
  const [collections, setCollections] = useState<CollectionApiItem[] | null>(null);
  const [documents, setDocuments] = useState<DocumentApiItem[] | null>(null);
  const [selectedCollectionId, setSelectedCollectionId] = useState<string>("");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [docTitle, setDocTitle] = useState("");
  const [uploading, setUploading] = useState(false);

  const [newColName, setNewColName] = useState("");
  const [newColDesc, setNewColDesc] = useState("");
  const [newColVis, setNewColVis] = useState<"org_wide" | "restricted">("org_wide");
  const [showNewCol, setShowNewCol] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const sync = () => setSession(getStoredSession());
    sync();
    window.addEventListener(SESSION_CHANGE_EVENT, sync);
    return () => window.removeEventListener(SESSION_CHANGE_EVENT, sync);
  }, []);

  useEffect(() => {
    if (!session) {
      setCollections(null);
      setDocuments(null);
      return;
    }
    setError(null);
    Promise.all([fetchCollections(session.access_token), fetchDocuments(session.access_token)])
      .then(([cols, docs]) => {
        setCollections(cols);
        setDocuments(docs);
        if (cols.length > 0 && !selectedCollectionId) {
          setSelectedCollectionId(cols[0].id);
        }
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load documents."));
  }, [session, selectedCollectionId]);

  useEffect(() => {
    if (!session || !documents) return;
    const hasInFlight = documents.some((d) =>
      ["pending", "parsing", "chunking", "embedding"].includes(d.status),
    );
    if (!hasInFlight) return;
    const timer = setInterval(() => {
      fetchDocuments(session.access_token)
        .then((docs) => setDocuments(docs))
        .catch(() => {});
    }, 2500);
    return () => clearInterval(timer);
  }, [session, documents]);

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!session || !selectedFile || !selectedCollectionId) return;
    setError(null);
    setUploading(true);
    try {
      const created = await uploadDocument(session.access_token, {
        collectionId: selectedCollectionId,
        file: selectedFile,
        title: docTitle || undefined,
      });
      setDocuments((prev) => (prev ? [created, ...prev] : [created]));
      setSelectedFile(null);
      setDocTitle("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Document upload failed.");
    } finally {
      setUploading(false);
    }
  };

  const handleCreateCollection = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!session) return;
    setError(null);
    try {
      const created = await createCollection(session.access_token, {
        name: newColName,
        description: newColDesc,
        visibility: newColVis,
      });
      setCollections((prev) => (prev ? [...prev, created] : [created]));
      setSelectedCollectionId(created.id);
      setNewColName("");
      setNewColDesc("");
      setShowNewCol(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create collection.");
    }
  };

  const handleDelete = async (docId: string) => {
    if (!session) return;
    try {
      await deleteDocument(session.access_token, docId);
      setDocuments((prev) => (prev ? prev.filter((d) => d.id !== docId) : prev));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete document.");
    }
  };

  const canManage =
    session?.user.role === "org_admin" || session?.user.role === "knowledge_manager";

  const collectionMap = new Map((collections ?? []).map((c) => [c.id, c.name]));

  const filteredPreviewDocs = PREVIEW_DOCUMENTS.filter(
    (doc) =>
      doc.title.toLowerCase().includes(filter.toLowerCase()) ||
      doc.collection.toLowerCase().includes(filter.toLowerCase()),
  );

  const filteredLiveDocs = (documents ?? []).filter(
    (doc) =>
      doc.title.toLowerCase().includes(filter.toLowerCase()) ||
      doc.filename.toLowerCase().includes(filter.toLowerCase()),
  );

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Documents & Collections</h1>
          <p className="text-sm text-muted-foreground">
            Upload enterprise files, monitor ingestion stages, and manage collection ACLs.
          </p>
        </div>
        <div className="flex items-center gap-2">
          {canManage && (
            <Button variant="outline" onClick={() => setShowNewCol((prev) => !prev)}>
              <FolderPlus className="h-4 w-4" />
              New Collection
            </Button>
          )}
          {!session && (
            <Link href="/login">
              <Button>Sign In to Upload</Button>
            </Link>
          )}
        </div>
      </div>

      {error && (
        <div className="rounded-md border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-400">
          {error}
        </div>
      )}

      {/* New Collection Form */}
      {showNewCol && canManage && (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Create Knowledge Collection</CardTitle>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleCreateCollection} className="grid gap-3 sm:grid-cols-4">
              <Input
                required
                placeholder="Collection name"
                value={newColName}
                onChange={(e) => setNewColName(e.target.value)}
              />
              <Input
                placeholder="Description"
                value={newColDesc}
                onChange={(e) => setNewColDesc(e.target.value)}
              />
              <select
                value={newColVis}
                onChange={(e) => setNewColVis(e.target.value as "org_wide" | "restricted")}
                className="h-9 rounded-md border border-input bg-background px-3 text-sm"
              >
                <option value="org_wide">Org-wide</option>
                <option value="restricted">Restricted ACL</option>
              </select>
              <Button type="submit">Create Collection</Button>
            </form>
          </CardContent>
        </Card>
      )}

      {/* Upload Form (Authenticated Editors) */}
      {session && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <FileUp className="h-4 w-4 text-primary" />
              Upload & Ingest Document
            </CardTitle>
            <CardDescription>
              Supported formats: PDF, DOCX, Markdown, TXT, CSV (parsed, chunked, and embedded).
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleUpload} className="grid gap-3 sm:grid-cols-4">
              <select
                value={selectedCollectionId}
                onChange={(e) => setSelectedCollectionId(e.target.value)}
                className="h-9 rounded-md border border-input bg-background px-3 text-sm"
                required
              >
                {(collections ?? []).map((col) => (
                  <option key={col.id} value={col.id}>
                    {col.name}
                  </option>
                ))}
              </select>
              <Input
                placeholder="Optional display title"
                value={docTitle}
                onChange={(e) => setDocTitle(e.target.value)}
              />
              <Input
                type="file"
                accept=".pdf,.docx,.md,.markdown,.txt,.csv"
                onChange={(e) => setSelectedFile(e.target.files?.[0] ?? null)}
                required
              />
              <Button type="submit" disabled={uploading || !selectedFile}>
                {uploading ? "Ingesting..." : "Upload Document"}
              </Button>
            </form>
          </CardContent>
        </Card>
      )}

      {/* Collections Grid */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {(collections ?? PREVIEW_COLLECTIONS).map((col) => (
          <Card key={col.id}>
            <CardHeader className="pb-2">
              <div className="flex items-center justify-between">
                {col.visibility === "restricted" ? (
                  <FolderLock className="h-4 w-4 text-violet-400" />
                ) : (
                  <Globe className="h-4 w-4 text-primary" />
                )}
                <Badge variant={col.visibility === "restricted" ? "restricted" : "secondary"}>
                  {col.visibility === "restricted" ? "Restricted" : "Org-wide"}
                </Badge>
              </div>
              <CardTitle className="pt-2 text-sm">{col.name}</CardTitle>
              <CardDescription className="text-xs">{col.description}</CardDescription>
            </CardHeader>
            {"documentCount" in col && (
              <CardContent className="font-mono text-xs text-muted-foreground">
                {col.documentCount} indexed files
              </CardContent>
            )}
          </Card>
        ))}
      </div>

      {/* Document Ingestion Pipeline Table */}
      <Card>
        <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <CardTitle>Ingestion Pipeline</CardTitle>
            <CardDescription>
              Object storage → parser → chunker → pgvector HNSW index
            </CardDescription>
          </div>
          <div className="relative w-full sm:w-64">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
            <Input
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
              placeholder="Filter documents..."
              className="pl-9"
            />
          </div>
        </CardHeader>
        <CardContent>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b text-xs uppercase text-muted-foreground">
                  <th className="py-2.5 pr-4">Document</th>
                  <th className="py-2.5 pr-4">Collection</th>
                  <th className="py-2.5 pr-4">Format / Size</th>
                  <th className="py-2.5 pr-4">Pages / Chunks</th>
                  <th className="py-2.5 pr-4">Status</th>
                  <th className="py-2.5">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {session
                  ? filteredLiveDocs.map((doc) => (
                      <tr key={doc.id} className="hover:bg-muted/30">
                        <td className="py-3 pr-4 font-medium">{doc.title}</td>
                        <td className="py-3 pr-4 text-muted-foreground">
                          {collectionMap.get(doc.collection_id) ?? doc.collection_id}
                        </td>
                        <td className="py-3 pr-4 font-mono text-xs">
                          {doc.filename} · {(doc.size_bytes / 1024).toFixed(1)} KB
                        </td>
                        <td className="py-3 pr-4 font-mono text-xs">
                          {doc.page_count}p / {doc.chunk_count}c
                        </td>
                        <td className="py-3 pr-4">
                          <Badge
                            variant={
                              doc.status === "indexed"
                                ? "default"
                                : doc.status === "failed"
                                  ? "destructive"
                                  : "warning"
                            }
                          >
                            {doc.status}
                          </Badge>
                        </td>
                        <td className="py-3">
                          {canManage && (
                            <Button
                              variant="ghost"
                              size="icon"
                              onClick={() => handleDelete(doc.id)}
                              aria-label="Delete document"
                            >
                              <Trash2 className="h-4 w-4 text-muted-foreground hover:text-rose-400" />
                            </Button>
                          )}
                        </td>
                      </tr>
                    ))
                  : filteredPreviewDocs.map((doc) => (
                      <tr key={doc.id} className="hover:bg-muted/30">
                        <td className="py-3 pr-4 font-medium">{doc.title}</td>
                        <td className="py-3 pr-4 text-muted-foreground">{doc.collection}</td>
                        <td className="py-3 pr-4 font-mono text-xs">
                          {doc.mimeType} · {doc.sizeLabel}
                        </td>
                        <td className="py-3 pr-4 font-mono text-xs">{doc.pages}p</td>
                        <td className="py-3 pr-4">
                          <Badge
                            variant={
                              doc.status === "indexed"
                                ? "default"
                                : doc.status === "failed"
                                  ? "destructive"
                                  : "warning"
                            }
                          >
                            {doc.status}
                          </Badge>
                        </td>
                        <td className="py-3 font-mono text-xs text-muted-foreground">
                          {doc.updatedAt}
                        </td>
                      </tr>
                    ))}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
