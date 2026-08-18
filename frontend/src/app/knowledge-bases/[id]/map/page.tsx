"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

import type { MapPoint } from "@/components/pipeline/KnowledgeMapCanvas";
import { TopNav } from "@/components/top-nav";
import { api, ApiError, type EmbeddingMapPoint } from "@/lib/api";
import { useRequireAuth } from "@/lib/use-require-auth";

const KnowledgeMapCanvas = dynamic(() => import("@/components/pipeline/KnowledgeMapCanvas"), {
  ssr: false,
  loading: () => <div className="flex h-full items-center justify-center text-sm text-faint">Loading 3D…</div>,
});

export default function KnowledgeMapPage() {
  const { user, loading } = useRequireAuth();
  const params = useParams();
  const kbId = Array.isArray(params.id) ? params.id[0] : (params.id as string);

  const [points, setPoints] = useState<EmbeddingMapPoint[]>([]);
  const [queryPoint, setQueryPoint] = useState<{ x: number; y: number; z: number } | null>(null);
  const [selected, setSelected] = useState<MapPoint | null>(null);
  const [query, setQuery] = useState("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!user) return;
    let active = true;
    api
      .embeddingMap(kbId)
      .then((d) => active && setPoints(d.points))
      .catch((e) => active && setError(e instanceof ApiError ? e.message : "Failed to load."));
    return () => {
      active = false;
    };
  }, [user, kbId]);

  async function runQuery() {
    if (!query.trim()) return;
    setError(null);
    try {
      const d = await api.embeddingMapQuery(kbId, query.trim());
      setPoints(d.points);
      setQueryPoint(d.query_point);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Query failed.");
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
      <main className="mx-auto w-full max-w-6xl flex-1 px-5 py-8">
        <Link href={`/knowledge-bases/${kbId}`} className="text-sm text-faint hover:text-muted">
          ← Knowledge base
        </Link>
        <h1 className="mt-2 text-2xl font-semibold tracking-tight">3D knowledge map</h1>
        <p className="mb-4 mt-1 text-sm text-muted">
          Each point is a real document chunk, positioned by its actual embedding (PCA to 3D). Run a
          query to highlight the chunks the retriever selects.
        </p>

        {error && <div className="mb-4 rounded-xl border border-danger/40 bg-danger/10 px-4 py-3 text-sm text-danger">{error}</div>}

        <div className="mb-4 flex gap-2">
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && runQuery()}
            placeholder="Ask a question to highlight retrieved chunks…"
            className="flex-1 rounded-lg border border-border bg-surface px-3.5 py-2.5 text-sm focus:border-accent focus:outline-none"
          />
          <button onClick={runQuery} className="rounded-lg bg-accent px-4 py-2.5 text-sm font-medium text-white hover:brightness-110">
            Highlight
          </button>
        </div>

        <div className="grid gap-4 lg:grid-cols-[1fr_260px]">
          <div className="glass h-[460px] overflow-hidden rounded-2xl">
            {points.length ? (
              <KnowledgeMapCanvas points={points as MapPoint[]} queryPoint={queryPoint} onSelect={setSelected} />
            ) : (
              <div className="flex h-full items-center justify-center text-sm text-faint">
                No chunks yet — upload and process a document first.
              </div>
            )}
          </div>
          <div className="glass rounded-2xl p-4 text-sm">
            {selected ? (
              <>
                <div className="mb-1 text-xs uppercase tracking-wide text-faint">Chunk</div>
                <div className="font-medium">{selected.filename}</div>
                {selected.retrieved && <div className="mt-1 text-xs text-success">Retrieved for this query</div>}
                <p className="mt-2 text-xs text-muted">{selected.snippet}…</p>
              </>
            ) : (
              <p className="text-xs text-faint">
                Click a point to inspect its chunk. Green points were selected by retrieval; the cyan
                marker is the query.
              </p>
            )}
          </div>
        </div>
      </main>
    </>
  );
}
