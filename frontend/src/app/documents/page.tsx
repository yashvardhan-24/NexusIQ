"use client";

import React, { useState } from "react";
import { FileUp, FolderLock, Globe, Search } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { PREVIEW_COLLECTIONS, PREVIEW_DOCUMENTS } from "@/lib/mock-data";

export default function DocumentsPage() {
  const [filter, setFilter] = useState("");
  const filteredDocs = PREVIEW_DOCUMENTS.filter(
    (doc) =>
      doc.title.toLowerCase().includes(filter.toLowerCase()) ||
      doc.collection.toLowerCase().includes(filter.toLowerCase()),
  );

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Documents & Collections</h1>
          <p className="text-sm text-muted-foreground">
            Upload enterprise files, monitor Celery ingestion stages, and manage collection ACLs.
          </p>
        </div>
        <Button>
          <FileUp className="h-4 w-4" />
          Upload Document
        </Button>
      </div>

      {/* Collections Grid */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {PREVIEW_COLLECTIONS.map((col) => (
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
            <CardContent className="font-mono text-xs text-muted-foreground">
              {col.documentCount} indexed files
            </CardContent>
          </Card>
        ))}
      </div>

      {/* Document Ingestion Pipeline Table */}
      <Card>
        <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <CardTitle>Ingestion Pipeline</CardTitle>
            <CardDescription>
              S3 object storage → parser → chunker → pgvector HNSW index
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
                  <th className="py-2.5 pr-4">Format</th>
                  <th className="py-2.5 pr-4">Pages</th>
                  <th className="py-2.5 pr-4">Status</th>
                  <th className="py-2.5">Updated</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {filteredDocs.map((doc) => (
                  <tr key={doc.id} className="hover:bg-muted/30">
                    <td className="py-3 pr-4 font-medium">{doc.title}</td>
                    <td className="py-3 pr-4 text-muted-foreground">{doc.collection}</td>
                    <td className="py-3 pr-4 font-mono text-xs">
                      {doc.mimeType} · {doc.sizeLabel}
                    </td>
                    <td className="py-3 pr-4 font-mono text-xs">{doc.pages}</td>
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
