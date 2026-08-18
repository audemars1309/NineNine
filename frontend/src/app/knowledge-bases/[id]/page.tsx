"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { DocumentUpload } from "@/components/document-upload";
import { StatusBadge } from "@/components/status-badge";
import { TopNav } from "@/components/top-nav";
import {
  api,
  ApiError,
  type DocumentSummary,
  type KnowledgeBase,
} from "@/lib/api";
import { useRequireAuth } from "@/lib/use-require-auth";

function humanSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

const isActive = (d: DocumentSummary) =>
  d.status === "uploaded" || d.status === "processing";

export default function KnowledgeBaseDetailPage() {
  const { user, loading } = useRequireAuth();
  const params = useParams();
  const kbId = Array.isArray(params.id) ? params.id[0] : (params.id as string);

  const [kb, setKb] = useState<KnowledgeBase | null>(null);
  const [docs, setDocs] = useState<DocumentSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notFound, setNotFound] = useState(false);
  const loadDocs = useCallback(async () => {
    try {
      setDocs(await api.listDocuments(kbId));
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) setNotFound(true);
      else setError(err instanceof ApiError ? err.message : "Failed to load documents.");
    }
  }, [kbId]);

  const loadKb = useCallback(async () => {
    try {
      setKb(await api.getKnowledgeBase(kbId));
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) setNotFound(true);
    }
  }, [kbId]);

  // Initial load via inline promise callbacks (setState runs after the await,
  // not synchronously in the effect body). loadKb/loadDocs are reused by handlers.
  useEffect(() => {
    if (!user) return;
    let active = true;
    api
      .getKnowledgeBase(kbId)
      .then((k) => active && setKb(k))
      .catch((err) => {
        if (active && err instanceof ApiError && err.status === 404) setNotFound(true);
      });
    api
      .listDocuments(kbId)
      .then((list) => active && setDocs(list))
      .catch((err) => {
        if (!active) return;
        if (err instanceof ApiError && err.status === 404) setNotFound(true);
        else setError(err instanceof ApiError ? err.message : "Failed to load documents.");
      });
    return () => {
      active = false;
    };
  }, [user, kbId]);

  // Poll while any document is still processing. This effect re-runs whenever
  // `docs` changes: it schedules one refetch 2s out, which updates `docs` and
  // re-triggers the effect — stopping automatically once nothing is active.
  useEffect(() => {
    if (!docs || !docs.some(isActive)) return;
    const timer = setTimeout(() => {
      void loadDocs();
    }, 2000);
    return () => clearTimeout(timer);
  }, [docs, loadDocs]);

  async function afterUpload() {
    await loadKb();
    await loadDocs();
  }

  async function handleReprocess(doc: DocumentSummary) {
    try {
      await api.reprocessDocument(doc.id);
      await loadDocs();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to reprocess.");
    }
  }

  async function handleDelete(doc: DocumentSummary) {
    if (!confirm(`Delete "${doc.filename}"?`)) return;
    try {
      await api.deleteDocument(doc.id);
      await loadKb();
      await loadDocs();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to delete.");
    }
  }

  if (loading || !user) {
    return (
      <>
        <TopNav />
        <main className="flex flex-1 items-center justify-center text-muted">Loading…</main>
      </>
    );
  }

  if (notFound) {
    return (
      <>
        <TopNav />
        <main className="mx-auto w-full max-w-5xl flex-1 px-5 py-16 text-center">
          <p className="text-muted">This knowledge base does not exist.</p>
          <Link href="/knowledge-bases" className="mt-4 inline-block text-accent-2 hover:underline">
            ← Back to knowledge bases
          </Link>
        </main>
      </>
    );
  }

  return (
    <>
      <TopNav />
      <main className="mx-auto w-full max-w-5xl flex-1 px-5 py-10">
        <Link href="/knowledge-bases" className="text-sm text-faint hover:text-muted">
          ← Knowledge bases
        </Link>
        <div className="mt-2 flex items-start justify-between gap-4">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight">{kb?.name ?? "…"}</h1>
            {kb?.description && <p className="mt-1 text-sm text-muted">{kb.description}</p>}
          </div>
          <div className="flex shrink-0 gap-2">
            <Link
              href={`/knowledge-bases/${kbId}/map`}
              className="rounded-lg border border-border px-4 py-2.5 text-sm font-medium text-muted transition-all hover:border-border-strong hover:text-foreground"
            >
              3D map
            </Link>
            <Link
              href={`/knowledge-bases/${kbId}/chat`}
              className="rounded-lg bg-accent px-4 py-2.5 text-sm font-medium text-white transition-all hover:brightness-110"
            >
              Open chat →
            </Link>
          </div>
        </div>

        <div className="mt-8">
          <DocumentUpload kbId={kbId} onUploaded={afterUpload} />
        </div>

        {error && (
          <div className="mt-6 rounded-xl border border-danger/40 bg-danger/10 px-4 py-3 text-sm text-danger">
            {error}
          </div>
        )}

        <h2 className="mb-3 mt-10 text-lg font-medium">Documents</h2>
        {docs === null ? (
          <p className="text-sm text-muted">Loading…</p>
        ) : docs.length === 0 ? (
          <div className="glass rounded-2xl p-10 text-center text-muted">
            No documents yet. Upload one above to extract, chunk, and embed it.
          </div>
        ) : (
          <div className="glass overflow-hidden rounded-2xl">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-border text-xs uppercase tracking-wide text-faint">
                  <tr>
                    <th className="px-4 py-3 font-medium">Document</th>
                    <th className="px-4 py-3 font-medium">Status</th>
                    <th className="px-4 py-3 font-medium">Chunks</th>
                    <th className="px-4 py-3 font-medium">Embeddings</th>
                    <th className="px-4 py-3 font-medium">Size</th>
                    <th className="px-4 py-3 text-right font-medium">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {docs.map((doc) => (
                    <tr key={doc.id} className="border-b border-border/50 last:border-0">
                      <td className="px-4 py-3">
                        <div className="font-medium">{doc.filename}</div>
                        <div className="mt-0.5 text-xs uppercase text-faint">
                          {doc.file_extension}
                        </div>
                        {doc.status === "failed" && doc.error_message && (
                          <div className="mt-1 text-xs text-danger">{doc.error_message}</div>
                        )}
                      </td>
                      <td className="px-4 py-3">
                        <StatusBadge status={doc.status} />
                      </td>
                      <td className="px-4 py-3 tabular-nums text-muted">{doc.chunk_count}</td>
                      <td className="px-4 py-3 text-muted">
                        {doc.embedding_model ? (
                          <span className="text-xs">{doc.embedding_model}</span>
                        ) : (
                          <span className="text-faint">—</span>
                        )}
                      </td>
                      <td className="px-4 py-3 tabular-nums text-muted">
                        {humanSize(doc.size_bytes)}
                      </td>
                      <td className="px-4 py-3">
                        <div className="flex items-center justify-end gap-3">
                          <button
                            onClick={() => handleReprocess(doc)}
                            disabled={isActive(doc)}
                            className="text-xs text-muted transition-colors hover:text-foreground disabled:opacity-40"
                          >
                            Reprocess
                          </button>
                          <button
                            onClick={() => handleDelete(doc)}
                            className="text-xs text-faint transition-colors hover:text-danger"
                          >
                            Delete
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </main>
    </>
  );
}
