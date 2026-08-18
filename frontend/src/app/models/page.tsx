"use client";

import { useEffect, useState } from "react";

import { TopNav } from "@/components/top-nav";
import { api, ApiError, type ModelInfo } from "@/lib/api";
import { useRequireAuth } from "@/lib/use-require-auth";

export default function ModelsPage() {
  const { user, loading } = useRequireAuth();
  const [models, setModels] = useState<ModelInfo[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);

  useEffect(() => {
    if (!user) return;
    let active = true;
    api
      .listModels()
      .then((list) => active && setModels(list))
      .catch((e) => active && setError(e instanceof ApiError ? e.message : "Failed to load."));
    return () => {
      active = false;
    };
  }, [user]);

  async function toggle(model: ModelInfo) {
    setError(null);
    setNote(null);
    try {
      const updated = await api.updateModel(model.id, !model.enabled);
      setModels((prev) => prev.map((m) => (m.id === updated.id ? updated : m)));
    } catch (e) {
      if (e instanceof ApiError && e.status === 403) setNote("Only administrators can enable/disable models.");
      else setError(e instanceof ApiError ? e.message : "Failed to update.");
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
      <main className="mx-auto w-full max-w-6xl flex-1 px-5 py-10">
        <h1 className="text-2xl font-semibold tracking-tight">Models</h1>
        <p className="mb-6 mt-1 text-sm text-muted">
          The normalized model registry the router chooses between. Pricing is configurable; API keys
          are never exposed here.
        </p>

        {error && <div className="mb-4 rounded-xl border border-danger/40 bg-danger/10 px-4 py-3 text-sm text-danger">{error}</div>}
        {note && <div className="mb-4 rounded-xl border border-warning/30 bg-warning/10 px-4 py-3 text-sm text-warning">{note}</div>}

        <div className="glass overflow-hidden rounded-2xl">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-border text-xs uppercase tracking-wide text-faint">
                <tr>
                  <th className="px-4 py-3 font-medium">Model</th>
                  <th className="px-4 py-3 font-medium">Provider</th>
                  <th className="px-4 py-3 font-medium">Tier</th>
                  <th className="px-4 py-3 font-medium">Input $/1k</th>
                  <th className="px-4 py-3 font-medium">Output $/1k</th>
                  <th className="px-4 py-3 font-medium">Context</th>
                  <th className="px-4 py-3 font-medium">Type</th>
                  <th className="px-4 py-3 font-medium">Latency</th>
                  <th className="px-4 py-3 font-medium">Status</th>
                </tr>
              </thead>
              <tbody>
                {models.map((m) => (
                  <tr key={m.id} className="border-b border-border/50 last:border-0">
                    <td className="px-4 py-3 font-medium">{m.display_name}</td>
                    <td className="px-4 py-3 text-muted">{m.provider}</td>
                    <td className="px-4 py-3 text-muted">{m.tier}</td>
                    <td className="px-4 py-3 tabular-nums">${m.input_price_per_1k}</td>
                    <td className="px-4 py-3 tabular-nums">${m.output_price_per_1k}</td>
                    <td className="px-4 py-3 tabular-nums">{(m.context_window / 1000).toFixed(0)}k</td>
                    <td className="px-4 py-3">
                      {m.is_local ? (
                        <span className="rounded bg-accent-2/15 px-1.5 py-0.5 text-xs text-accent-2">local</span>
                      ) : (
                        <span className="text-xs text-muted">cloud</span>
                      )}
                    </td>
                    <td className="px-4 py-3 tabular-nums text-muted">{m.avg_latency_ms ? `${m.avg_latency_ms} ms` : "—"}</td>
                    <td className="px-4 py-3">
                      <button
                        onClick={() => toggle(m)}
                        className={`rounded-full border px-2.5 py-1 text-xs ${
                          m.enabled
                            ? "border-success/40 bg-success/10 text-success"
                            : "border-border bg-surface text-faint"
                        }`}
                      >
                        {m.enabled ? "Enabled" : "Disabled"}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </main>
    </>
  );
}
