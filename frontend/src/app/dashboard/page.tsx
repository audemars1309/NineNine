"use client";

import { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { TopNav } from "@/components/top-nav";
import { api, ApiError, type BudgetState, type MetricsOverview, type ModelAnalyticsRow } from "@/lib/api";
import { useRequireAuth } from "@/lib/use-require-auth";

const PIE_COLORS = ["#6366f1", "#22d3ee", "#a855f7", "#34d399", "#fbbf24", "#f87171"];

function Stat({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="glass rounded-2xl p-4">
      <div className="text-[11px] uppercase tracking-wide text-faint">{label}</div>
      <div className="mt-1.5 text-2xl font-semibold tabular-nums">{value}</div>
      {hint && <div className="mt-0.5 text-xs text-muted">{hint}</div>}
    </div>
  );
}

function Panel({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="glass rounded-2xl p-5">
      <h2 className="mb-4 text-sm font-medium text-muted">{title}</h2>
      {children}
    </div>
  );
}

const usd = (n: number) => `$${n.toFixed(n < 0.01 ? 5 : 2)}`;

export default function DashboardPage() {
  const { user, loading } = useRequireAuth();
  const [m, setM] = useState<MetricsOverview | null>(null);
  const [models, setModels] = useState<ModelAnalyticsRow[]>([]);
  const [budget, setBudget] = useState<BudgetState | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!user) return;
    let active = true;
    Promise.all([api.metricsOverview(), api.modelAnalytics(), api.budgetStatus()])
      .then(([overview, ma, b]) => {
        if (!active) return;
        setM(overview);
        setModels(ma);
        setBudget(b);
      })
      .catch((e) => active && setError(e instanceof ApiError ? e.message : "Failed to load."));
    return () => {
      active = false;
    };
  }, [user]);

  if (loading || !user) {
    return (
      <>
        <TopNav />
        <main className="flex flex-1 items-center justify-center text-muted">Loading…</main>
      </>
    );
  }

  const modelDist = m ? Object.entries(m.models.model_distribution).map(([name, value]) => ({ name, value })) : [];
  const attribution = m
    ? Object.entries(m.cost.attribution)
        .filter(([, v]) => v > 0)
        .map(([name, value]) => ({ name: name.replace(/_/g, " "), value }))
    : [];

  return (
    <>
      <TopNav />
      <main className="mx-auto w-full max-w-6xl flex-1 px-5 py-10">
        <h1 className="text-2xl font-semibold tracking-tight">Dashboard</h1>
        <p className="mb-6 mt-1 text-sm text-muted">
          Live cost, token, model, and quality telemetry — all from real processed queries.
        </p>

        {error && (
          <div className="mb-6 rounded-xl border border-danger/40 bg-danger/10 px-4 py-3 text-sm text-danger">
            {error}
          </div>
        )}

        {m && !m.telemetry_available && (
          <div className="mb-6 rounded-xl border border-warning/30 bg-warning/10 px-4 py-3 text-sm text-warning">
            No queries processed yet. These figures are real and currently zero — ask questions in a
            knowledge base to populate them.
          </div>
        )}

        {m && (
          <>
            {/* Stat row */}
            <div className="mb-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <Stat label="Total queries" value={m.totals.total_queries.toLocaleString()} hint={`${m.totals.llm_calls_avoided} cache hits`} />
              <Stat label="Cost saved" value={usd(m.cost.cost_saved_usd)} hint={`${m.cost.savings_pct.toFixed(1)}% vs baseline`} />
              <Stat label="Total cost" value={usd(m.cost.total_cost_usd)} hint={`baseline ${usd(m.cost.baseline_cost_usd)}`} />
              <Stat label="Avg cost / query" value={usd(m.cost.avg_cost_per_query_usd)} />
              <Stat label="Cache hit rate" value={`${(m.cache.hit_rate * 100).toFixed(0)}%`} hint={`${m.cache.calls_avoided} calls avoided`} />
              <Stat label="Avg grounding" value={m.quality.avg_grounding_score?.toFixed(2) ?? "—"} />
              <Stat label="Avg latency" value={m.quality.avg_latency_ms != null ? `${m.quality.avg_latency_ms} ms` : "—"} />
              <Stat label="Escalation rate" value={`${(m.models.escalation_rate * 100).toFixed(0)}%`} />
            </div>

            <div className="mb-6 grid gap-4 lg:grid-cols-2">
              {/* Cost vs baseline */}
              <Panel title="Cost vs. baseline (naive RAG)">
                <div className="h-52">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={[
                        { name: "Baseline", usd: m.cost.baseline_cost_usd },
                        { name: "NineNine", usd: m.cost.total_cost_usd },
                      ]}
                    >
                      <XAxis dataKey="name" stroke="#626a7d" fontSize={12} />
                      <YAxis stroke="#626a7d" fontSize={11} />
                      <Tooltip
                        contentStyle={{ background: "#12151c", border: "1px solid #2a2f40", borderRadius: 8 }}
                        formatter={(v: number) => usd(v)}
                      />
                      <Bar dataKey="usd" radius={[6, 6, 0, 0]}>
                        <Cell fill="#f87171" />
                        <Cell fill="#34d399" />
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </Panel>

              {/* Savings attribution */}
              <Panel title="Where savings came from">
                {attribution.length ? (
                  <div className="h-52">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={attribution} layout="vertical" margin={{ left: 40 }}>
                        <XAxis type="number" stroke="#626a7d" fontSize={11} tickFormatter={(v) => usd(v)} />
                        <YAxis type="category" dataKey="name" stroke="#626a7d" fontSize={11} width={110} />
                        <Tooltip
                          contentStyle={{ background: "#12151c", border: "1px solid #2a2f40", borderRadius: 8 }}
                          formatter={(v: number) => usd(v)}
                        />
                        <Bar dataKey="value" fill="#6366f1" radius={[0, 6, 6, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                ) : (
                  <p className="text-sm text-faint">No savings recorded yet.</p>
                )}
              </Panel>
            </div>

            <div className="mb-6 grid gap-4 lg:grid-cols-3">
              <Panel title="Model distribution">
                {modelDist.length ? (
                  <div className="h-48">
                    <ResponsiveContainer width="100%" height="100%">
                      <PieChart>
                        <Pie data={modelDist} dataKey="value" nameKey="name" outerRadius={70} innerRadius={40}>
                          {modelDist.map((_, i) => (
                            <Cell key={i} fill={PIE_COLORS[i % PIE_COLORS.length]} />
                          ))}
                        </Pie>
                        <Tooltip contentStyle={{ background: "#12151c", border: "1px solid #2a2f40", borderRadius: 8 }} />
                      </PieChart>
                    </ResponsiveContainer>
                  </div>
                ) : (
                  <p className="text-sm text-faint">No model calls yet.</p>
                )}
                <div className="mt-2 text-xs text-muted">
                  Local: {m.models.local} · Cloud: {m.models.cloud}
                </div>
              </Panel>

              <Panel title="Tokens">
                <dl className="space-y-2 text-sm">
                  <Row label="Input" value={m.totals.input_tokens.toLocaleString()} />
                  <Row label="Output" value={m.totals.output_tokens.toLocaleString()} />
                  <Row label="Total" value={m.totals.total_tokens.toLocaleString()} />
                  <Row label="Saved (compression)" value={m.totals.tokens_saved.toLocaleString()} />
                </dl>
              </Panel>

              <Panel title="Retrieval & compression">
                <dl className="space-y-2 text-sm">
                  <Row label="Avg selected chunks" value={m.retrieval.avg_selected_chunks?.toFixed(1) ?? "—"} />
                  <Row label="Avg confidence" value={m.retrieval.avg_confidence?.toFixed(2) ?? "—"} />
                  <Row label="Compression ratio" value={m.compression.ratio != null ? `${(m.compression.ratio * 100).toFixed(0)}%` : "—"} />
                  <Row label="Avg citation coverage" value={m.quality.avg_citation_coverage?.toFixed(2) ?? "—"} />
                </dl>
              </Panel>
            </div>

            {/* Budget */}
            {budget && (
              <div className="mb-6">
                <Panel title="Budget">
                  <div className="grid gap-4 sm:grid-cols-2">
                    <BudgetBar label="Daily" spend={budget.daily_spend_usd} limit={budget.daily_budget_usd} util={budget.daily_utilization} />
                    <BudgetBar label="Monthly" spend={budget.monthly_spend_usd} limit={budget.monthly_budget_usd} util={budget.monthly_utilization} />
                  </div>
                  {budget.at_risk && (
                    <p className="mt-3 text-xs text-warning">
                      Budget at risk — the router prefers cheaper/local models (reliability preserved).
                    </p>
                  )}
                </Panel>
              </div>
            )}

            {/* Model analytics table */}
            <Panel title="Model analytics">
              {models.length ? (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-sm">
                    <thead className="border-b border-border text-xs uppercase tracking-wide text-faint">
                      <tr>
                        <th className="px-3 py-2 font-medium">Model</th>
                        <th className="px-3 py-2 font-medium">Provider</th>
                        <th className="px-3 py-2 font-medium">Queries</th>
                        <th className="px-3 py-2 font-medium">Avg cost</th>
                        <th className="px-3 py-2 font-medium">Avg latency</th>
                        <th className="px-3 py-2 font-medium">Grounding</th>
                        <th className="px-3 py-2 font-medium">Escalation</th>
                      </tr>
                    </thead>
                    <tbody>
                      {models.map((row) => (
                        <tr key={row.model} className="border-b border-border/50 last:border-0">
                          <td className="px-3 py-2 font-medium">
                            {row.model}
                            {row.is_local && <span className="ml-1 text-xs text-accent-2">local</span>}
                          </td>
                          <td className="px-3 py-2 text-muted">{row.provider}</td>
                          <td className="px-3 py-2 tabular-nums">{row.queries}</td>
                          <td className="px-3 py-2 tabular-nums">{usd(row.avg_cost_usd)}</td>
                          <td className="px-3 py-2 tabular-nums">{row.avg_latency_ms} ms</td>
                          <td className="px-3 py-2 tabular-nums">{row.avg_grounding?.toFixed(2) ?? "—"}</td>
                          <td className="px-3 py-2 tabular-nums">{(row.escalation_rate * 100).toFixed(0)}%</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p className="text-sm text-faint">No model calls recorded yet.</p>
              )}
            </Panel>
          </>
        )}
      </main>
    </>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between">
      <dt className="text-muted">{label}</dt>
      <dd className="tabular-nums">{value}</dd>
    </div>
  );
}

function BudgetBar({ label, spend, limit, util }: { label: string; spend: number; limit: number; util: number }) {
  const pct = Math.min(100, util * 100);
  const color = util >= 0.9 ? "bg-danger" : util >= 0.7 ? "bg-warning" : "bg-success";
  return (
    <div>
      <div className="mb-1 flex justify-between text-xs text-muted">
        <span>{label}</span>
        <span className="tabular-nums">
          ${spend.toFixed(4)} / ${limit.toFixed(2)}
        </span>
      </div>
      <div className="h-2 overflow-hidden rounded-full bg-surface">
        <div className={`h-full ${color}`} style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}
