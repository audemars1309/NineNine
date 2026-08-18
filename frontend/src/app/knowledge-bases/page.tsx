"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { TopNav } from "@/components/top-nav";
import { Button, Field } from "@/components/ui";
import { api, ApiError, type KnowledgeBase } from "@/lib/api";
import { useRequireAuth } from "@/lib/use-require-auth";

export default function KnowledgeBasesPage() {
  const { user, loading } = useRequireAuth();
  const [items, setItems] = useState<KnowledgeBase[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [creating, setCreating] = useState(false);

  const refresh = useCallback(async () => {
    try {
      setItems(await api.listKnowledgeBases());
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load knowledge bases.");
    }
  }, []);

  // Initial load uses inline promise callbacks (setState runs after the await,
  // never synchronously in the effect body). `refresh` is reused by handlers.
  useEffect(() => {
    if (!user) return;
    let active = true;
    api
      .listKnowledgeBases()
      .then((list) => active && setItems(list))
      .catch(
        (err) =>
          active &&
          setError(err instanceof ApiError ? err.message : "Failed to load knowledge bases."),
      );
    return () => {
      active = false;
    };
  }, [user]);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    if (!name.trim()) return;
    setCreating(true);
    setError(null);
    try {
      await api.createKnowledgeBase(name.trim(), description.trim() || undefined);
      setName("");
      setDescription("");
      await refresh();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to create.");
    } finally {
      setCreating(false);
    }
  }

  async function handleDelete(kb: KnowledgeBase) {
    if (!confirm(`Delete "${kb.name}" and all its documents? This cannot be undone.`)) {
      return;
    }
    try {
      await api.deleteKnowledgeBase(kb.id);
      await refresh();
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

  return (
    <>
      <TopNav />
      <main className="mx-auto w-full max-w-5xl flex-1 px-5 py-10">
        <h1 className="text-2xl font-semibold tracking-tight">Knowledge bases</h1>
        <p className="mb-8 mt-1 text-sm text-muted">
          Each knowledge base is an isolated collection of documents, chunks, and
          embeddings.
        </p>

        {error && (
          <div className="mb-6 rounded-xl border border-danger/40 bg-danger/10 px-4 py-3 text-sm text-danger">
            {error}
          </div>
        )}

        {/* Create */}
        <form
          onSubmit={handleCreate}
          className="glass mb-8 grid gap-4 rounded-2xl p-5 sm:grid-cols-[1fr_1fr_auto] sm:items-end"
        >
          <Field
            label="New knowledge base"
            placeholder="e.g. Customer Support"
            value={name}
            onChange={(e) => setName(e.target.value)}
            maxLength={200}
          />
          <Field
            label="Description (optional)"
            placeholder="What's in here?"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            maxLength={2000}
          />
          <Button type="submit" disabled={creating || !name.trim()}>
            {creating ? "Creating…" : "Create"}
          </Button>
        </form>

        {/* List */}
        {items === null ? (
          <p className="text-sm text-muted">Loading…</p>
        ) : items.length === 0 ? (
          <div className="glass rounded-2xl p-10 text-center text-muted">
            No knowledge bases yet. Create your first one above.
          </div>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {items.map((kb) => (
              <div
                key={kb.id}
                className="glass flex flex-col rounded-2xl p-5 transition-colors hover:border-border-strong"
              >
                <Link href={`/knowledge-bases/${kb.id}`} className="flex-1">
                  <h2 className="text-base font-medium">{kb.name}</h2>
                  {kb.description && (
                    <p className="mt-1 line-clamp-2 text-sm text-muted">{kb.description}</p>
                  )}
                  <div className="mt-4 flex items-center gap-3 text-xs text-faint">
                    <span>
                      {kb.document_count} document{kb.document_count === 1 ? "" : "s"}
                    </span>
                    <span>·</span>
                    <span>{new Date(kb.created_at).toLocaleDateString()}</span>
                  </div>
                </Link>
                <div className="mt-4 flex items-center justify-between border-t border-border/60 pt-3">
                  <Link
                    href={`/knowledge-bases/${kb.id}`}
                    className="text-sm text-accent-2 hover:underline"
                  >
                    Open →
                  </Link>
                  <button
                    onClick={() => handleDelete(kb)}
                    className="text-xs text-faint transition-colors hover:text-danger"
                  >
                    Delete
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </main>
    </>
  );
}
