"use client";

import dynamic from "next/dynamic";
import { useEffect, useMemo, useState } from "react";

import type { CQPoint } from "@/components/pipeline/CostQualityCanvas";
import { TopNav } from "@/components/top-nav";
import {
  api,
  ApiError,
  type EvaluationRunSummary,
  type KnowledgeBase,
  type ModelInfo,
} from "@/lib/api";
import { useRequireAuth } from "@/lib/use-require-auth";

const CostQualityCanvas = dynamic(() => import("@/components/pipeline/CostQualityCanvas"), {
  ssr: false,
  loading: () => <div className="flex h-full items-center justify-center text-sm text-faint">Loading 3D…</div>,
});

const VARIANT_COLOR: Record<string, string> = {
  direct_llm: "#f87171",
  standard_rag: "#fbbf24",
  full_ninenine: "#34d399",
  model: "#a855f7",
};

interface Variant {
  key: string;
  name: string;
  category: string;
}
interface Benchmark {
  key: string;
  name: string;
  total_questions: number;
}

const agg = (r: EvaluationRunSummary, k: string): string => {
  const v = r.aggregates?.[k];
  return v == null ? "—" : typeof v === "number" ? v.toFixed(k.includes("cost") ? 5 : 3) : String(v);
};

export default function EvaluationPage() {
  const { user, loading } = useRequireAuth();
  const [kbs, setKbs] = useState<KnowledgeBase[]>([]);
  const [variants, setVariants] = useState<Variant[]>([]);
  const [benchmarks, setBenchmarks] = useState<Benchmark[]>([]);
  const [models, setModels] = useState<ModelInfo[]>([]);
  const [runs, setRuns] = useState<EvaluationRunSummary[]>([]);

  const [kbId, setKbId] = useState("");
  const [variant, setVariant] = useState("full_ninenine");
  const [benchmark, setBenchmark] = useState("support_policies");
  const [forcedModel, setForcedModel] = useState("");
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!user) return;
    let active = true;
    Promise.all([
      api.listKnowledgeBases(),
      api.listVariants(),
      api.listBenchmarks(),
      api.listModels(),
      api.listEvaluationRuns(),
    ])
      .then(([k, v, b, m, r]) => {
        if (!active) return;
        setKbs(k);
        if (k.length) setKbId(k[0].id);
        setVariants(v);
        setBenchmarks(b);
        setModels(m.filter((x) => x.enabled));
        setRuns(r);
      })
      .catch((e) => active && setError(e instanceof ApiError ? e.message : "Failed to load."));
    return () => {
      active = false;
    };
  }, [user]);

  async function runEvaluation() {
    if (!kbId) {
      setError("Select a knowledge base first.");
      return;
    }
    setError(null);
    setRunning(true);
    try {
      const spec = variants.find((v) => v.key === variant);
      await api.createEvaluationRun({
        knowledge_base_id: kbId,
        name: spec?.name ?? variant,
        variant,
        benchmark,
        forced_model: variant === "model" ? forcedModel : undefined,
      });
      setRuns(await api.listEvaluationRuns());
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Run failed.");
    } finally {
      setRunning(false);
    }
  }

  async function remove(id: string) {
    await api.deleteEvaluationRun(id);
    setRuns((prev) => prev.filter((r) => r.id !== id));
  }

  const cqPoints = useMemo<CQPoint[]>(
    () =>
      runs
        .filter((r) => r.aggregates && r.aggregates.avg_cost_usd != null)
        .map((r) => ({
          label: r.name,
          cost: (r.aggregates?.avg_cost_usd as number) ?? 0,
          grounding: (r.aggregates?.avg_grounding as number) ?? null,
          latency: (r.aggregates?.avg_latency_ms as number) ?? 0,
          color: VARIANT_COLOR[r.variant] ?? "#6366f1",
        })),
    [runs],
  );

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
        <h1 className="text-2xl font-semibold tracking-tight">Evaluation Lab</h1>
        <p className="mb-6 mt-1 text-sm text-muted">
          Run baselines (Direct LLM, Standard RAG), ablations, and full NineNine against a benchmark.
          Metrics are measured; answer accuracy needs labeled data and is reported as unavailable.
        </p>

        {error && <div className="mb-4 rounded-xl border border-danger/40 bg-danger/10 px-4 py-3 text-sm text-danger">{error}</div>}

        {kbs.length === 0 ? (
          <div className="glass rounded-2xl p-8 text-center text-muted">
            Create a knowledge base with documents first, then run evaluations against it.
          </div>
        ) : (
          <div className="glass mb-8 grid gap-4 rounded-2xl p-5 sm:grid-cols-2 lg:grid-cols-5 lg:items-end">
            <Select label="Knowledge base" value={kbId} onChange={setKbId} options={kbs.map((k) => ({ value: k.id, label: k.name }))} />
            <Select
              label="Variant"
              value={variant}
              onChange={setVariant}
              options={[...variants.map((v) => ({ value: v.key, label: v.name })), { value: "model", label: "Single model" }]}
            />
            <Select label="Benchmark" value={benchmark} onChange={setBenchmark} options={benchmarks.map((b) => ({ value: b.key, label: `${b.name} (${b.total_questions}q)` }))} />
            {variant === "model" ? (
              <Select label="Model" value={forcedModel} onChange={setForcedModel} options={models.map((m) => ({ value: m.model_name, label: m.display_name }))} />
            ) : (
              <div />
            )}
            <button
              onClick={runEvaluation}
              disabled={running}
              className="rounded-lg bg-accent px-4 py-2.5 text-sm font-medium text-white hover:brightness-110 disabled:opacity-50"
            >
              {running ? "Running…" : "Run evaluation"}
            </button>
          </div>
        )}

        <h2 className="mb-3 text-lg font-medium">Runs comparison</h2>
        {runs.length === 0 ? (
          <p className="text-sm text-faint">No evaluation runs yet.</p>
        ) : (
          <div className="glass overflow-hidden rounded-2xl">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-border text-xs uppercase tracking-wide text-faint">
                  <tr>
                    <th className="px-3 py-2 font-medium">Run</th>
                    <th className="px-3 py-2 font-medium">Variant</th>
                    <th className="px-3 py-2 font-medium">Q</th>
                    <th className="px-3 py-2 font-medium">Avg cost</th>
                    <th className="px-3 py-2 font-medium">Avg baseline</th>
                    <th className="px-3 py-2 font-medium">Grounding</th>
                    <th className="px-3 py-2 font-medium">Cache hit</th>
                    <th className="px-3 py-2 font-medium">Escalation</th>
                    <th className="px-3 py-2" />
                  </tr>
                </thead>
                <tbody>
                  {runs.map((r) => (
                    <tr key={r.id} className="border-b border-border/50 last:border-0">
                      <td className="px-3 py-2 font-medium">{r.name}</td>
                      <td className="px-3 py-2 text-muted">{r.variant}</td>
                      <td className="px-3 py-2 tabular-nums">{r.total_questions}</td>
                      <td className="px-3 py-2 tabular-nums">${agg(r, "avg_cost_usd")}</td>
                      <td className="px-3 py-2 tabular-nums">${agg(r, "avg_baseline_usd")}</td>
                      <td className="px-3 py-2 tabular-nums">{agg(r, "avg_grounding")}</td>
                      <td className="px-3 py-2 tabular-nums">{agg(r, "cache_hit_rate")}</td>
                      <td className="px-3 py-2 tabular-nums">{agg(r, "escalation_rate")}</td>
                      <td className="px-3 py-2 text-right">
                        <button onClick={() => remove(r.id)} className="text-xs text-faint hover:text-danger">
                          Delete
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {cqPoints.length > 0 && (
          <div className="mt-8">
            <h2 className="mb-1 text-lg font-medium">Cost · quality · latency (3D)</h2>
            <p className="mb-3 text-sm text-muted">
              Each run plotted by real measured cost (x), grounding (y), and latency (z). This is the
              cost–quality tradeoff behind the hypothesis — measured, not asserted.
            </p>
            <div className="glass h-[420px] overflow-hidden rounded-2xl">
              <CostQualityCanvas points={cqPoints} />
            </div>
          </div>
        )}
      </main>
    </>
  );
}

function Select({
  label,
  value,
  onChange,
  options,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  options: { value: string; label: string }[];
}) {
  return (
    <label className="block">
      <span className="mb-1 block text-xs text-muted">{label}</span>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm focus:border-accent focus:outline-none"
      >
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </label>
  );
}
