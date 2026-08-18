"use client";

import { useState } from "react";
import { Bar, BarChart, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { TopNav } from "@/components/top-nav";
import { api, ApiError, type SimulatorResult } from "@/lib/api";
import { useRequireAuth } from "@/lib/use-require-auth";

const FIELDS: { key: string; label: string; step?: number }[] = [
  { key: "queries_per_day", label: "Queries / day" },
  { key: "users", label: "Users" },
  { key: "avg_input_tokens", label: "Avg input tokens" },
  { key: "avg_output_tokens", label: "Avg output tokens" },
];

export default function SimulatorPage() {
  const { user, loading } = useRequireAuth();
  const [form, setForm] = useState<Record<string, number>>({
    queries_per_day: 1000,
    users: 1,
    avg_input_tokens: 1200,
    avg_output_tokens: 250,
    cache_hit_rate: 0.3,
    compression_ratio: 0.6,
    small: 0.7,
    medium: 0.25,
    large: 0.05,
  });
  const [result, setResult] = useState<SimulatorResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function run() {
    setError(null);
    try {
      const res = await api.simulate({
        queries_per_day: form.queries_per_day,
        users: form.users,
        avg_input_tokens: form.avg_input_tokens,
        avg_output_tokens: form.avg_output_tokens,
        cache_hit_rate: form.cache_hit_rate,
        compression_ratio: form.compression_ratio,
        model_mix: { small: form.small, medium: form.medium, large: form.large },
      });
      setResult(res);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Simulation failed.");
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

  const chartData = result
    ? [
        { name: "Direct LLM", usd: result.systems.direct_llm.monthly_usd },
        { name: "Standard RAG", usd: result.systems.standard_rag.monthly_usd },
        { name: "NineNine", usd: result.systems.ninenine.monthly_usd },
      ]
    : [];

  return (
    <>
      <TopNav />
      <main className="mx-auto w-full max-w-5xl flex-1 px-5 py-10">
        <h1 className="text-2xl font-semibold tracking-tight">Cost simulator</h1>
        <p className="mb-6 mt-1 text-sm text-muted">
          Projected monthly cost across Direct LLM, Standard RAG, and NineNine using real configured
          model pricing. <span className="text-warning">Projections, not actual usage.</span>
        </p>

        {error && <div className="mb-4 rounded-xl border border-danger/40 bg-danger/10 px-4 py-3 text-sm text-danger">{error}</div>}

        <div className="glass mb-6 grid gap-4 rounded-2xl p-5 sm:grid-cols-2 lg:grid-cols-4">
          {FIELDS.map((f) => (
            <label key={f.key} className="block">
              <span className="mb-1 block text-xs text-muted">{f.label}</span>
              <input
                type="number"
                value={form[f.key]}
                onChange={(e) => setForm({ ...form, [f.key]: Number(e.target.value) })}
                className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm focus:border-accent focus:outline-none"
              />
            </label>
          ))}
          <Slider label="Cache hit rate" value={form.cache_hit_rate} onChange={(v) => setForm({ ...form, cache_hit_rate: v })} />
          <Slider label="Compression (kept)" value={form.compression_ratio} min={0.1} onChange={(v) => setForm({ ...form, compression_ratio: v })} />
          <Slider label="Model mix: small" value={form.small} onChange={(v) => setForm({ ...form, small: v })} />
          <Slider label="Model mix: large" value={form.large} onChange={(v) => setForm({ ...form, large: v })} />
        </div>

        <button
          onClick={run}
          className="mb-6 rounded-lg bg-accent px-5 py-2.5 text-sm font-medium text-white hover:brightness-110"
        >
          Run simulation
        </button>

        {result && (
          <div className="grid gap-4 lg:grid-cols-2">
            <div className="glass rounded-2xl p-5">
              <h2 className="mb-4 text-sm font-medium text-muted">Projected monthly cost</h2>
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData}>
                    <XAxis dataKey="name" stroke="#626a7d" fontSize={12} />
                    <YAxis stroke="#626a7d" fontSize={11} />
                    <Tooltip
                      contentStyle={{ background: "#12151c", border: "1px solid #2a2f40", borderRadius: 8 }}
                      formatter={(v: number) => `$${v.toFixed(2)}`}
                    />
                    <Bar dataKey="usd" radius={[6, 6, 0, 0]}>
                      <Cell fill="#f87171" />
                      <Cell fill="#fbbf24" />
                      <Cell fill="#34d399" />
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
            <div className="glass rounded-2xl p-5">
              <h2 className="mb-4 text-sm font-medium text-muted">Projected savings</h2>
              <dl className="space-y-3 text-sm">
                <div className="flex justify-between">
                  <dt className="text-muted">vs. Direct LLM (monthly)</dt>
                  <dd className="tabular-nums text-success">
                    ${result.projected_savings.vs_direct_llm_monthly_usd.toFixed(2)} (
                    {result.projected_savings.vs_direct_llm_pct.toFixed(1)}%)
                  </dd>
                </div>
                <div className="flex justify-between">
                  <dt className="text-muted">vs. Standard RAG (monthly)</dt>
                  <dd className="tabular-nums text-success">
                    ${result.projected_savings.vs_standard_rag_monthly_usd.toFixed(2)}
                  </dd>
                </div>
                <div className="flex justify-between border-t border-border pt-3">
                  <dt className="text-muted">NineNine annual (projected)</dt>
                  <dd className="tabular-nums">${result.systems.ninenine.annual_usd.toFixed(2)}</dd>
                </div>
              </dl>
            </div>
          </div>
        )}
      </main>
    </>
  );
}

function Slider({
  label,
  value,
  onChange,
  min = 0,
}: {
  label: string;
  value: number;
  onChange: (v: number) => void;
  min?: number;
}) {
  return (
    <label className="block">
      <span className="mb-1 block text-xs text-muted">
        {label}: <span className="text-foreground">{value.toFixed(2)}</span>
      </span>
      <input
        type="range"
        min={min}
        max={1}
        step={0.05}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        className="w-full accent-[color:var(--accent)]"
      />
    </label>
  );
}
