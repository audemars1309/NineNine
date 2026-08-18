"use client";

import { useState } from "react";

import type { Analysis } from "@/lib/api";

const NODE_LABELS: [string, string][] = [
  ["semantic_cache", "Cache"],
  ["query_analyzer", "Analyze"],
  ["hybrid_retrieval", "Retrieve"],
  ["reranker", "Rerank"],
  ["adaptive_retrieval", "Adaptive"],
  ["context_compressor", "Compress"],
  ["cost_quality_router", "Route"],
  ["small_llm", "Small"],
  ["medium_llm", "Medium"],
  ["large_llm", "Large"],
  ["grounding_validator", "Ground"],
  ["escalation", "Escalate"],
  ["final_answer", "Answer"],
];

const STATUS_COLOR: Record<string, string> = {
  completed: "bg-success/20 text-success border-success/40",
  processing: "bg-accent-2/20 text-accent-2 border-accent-2/40",
  skipped: "bg-surface text-faint border-border",
  failed: "bg-danger/20 text-danger border-danger/40",
  idle: "bg-surface text-faint border-border",
};

function Chip({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border border-border bg-surface/60 px-2.5 py-1.5">
      <div className="text-[10px] uppercase tracking-wide text-faint">{label}</div>
      <div className="text-sm font-medium tabular-nums">{value}</div>
    </div>
  );
}

/** The "NineNine Analysis" — real execution telemetry for one answer. */
export function NineNineAnalysis({ analysis }: { analysis: Analysis }) {
  const [open, setOpen] = useState(false);
  const cost = analysis.cost;
  const nodes = analysis.node_states ?? {};

  return (
    <div className="mt-3 rounded-xl border border-border bg-surface/40">
      <button
        onClick={() => setOpen((o) => !o)}
        className="flex w-full items-center justify-between px-3 py-2 text-left text-xs text-muted hover:text-foreground"
      >
        <span className="flex items-center gap-2">
          <span className="font-mono text-accent-2">NineNine Analysis</span>
          {analysis.cache.hit ? (
            <span className="rounded bg-success/20 px-1.5 py-0.5 text-success">cache hit</span>
          ) : (
            <span className="text-faint">{analysis.llm.model}</span>
          )}
          {analysis.escalation?.occurred && (
            <span className="rounded bg-warning/20 px-1.5 py-0.5 text-warning">escalated</span>
          )}
        </span>
        <span>{open ? "▲" : "▼"}</span>
      </button>

      {open && (
        <div className="space-y-3 border-t border-border px-3 py-3">
          {/* Pipeline node states (real execution path) */}
          <div className="flex flex-wrap gap-1">
            {NODE_LABELS.filter(([k]) => k in nodes).map(([key, label]) => (
              <span
                key={key}
                className={`rounded border px-1.5 py-0.5 text-[10px] ${
                  STATUS_COLOR[nodes[key]] ?? STATUS_COLOR.idle
                }`}
                title={`${label}: ${nodes[key]}`}
              >
                {label}
              </span>
            ))}
          </div>

          {/* Key metrics */}
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            <Chip
              label="Cost"
              value={`$${cost.actual_usd.toFixed(5)}`}
            />
            <Chip label="Baseline" value={`$${cost.baseline_usd.toFixed(5)}`} />
            <Chip label="Saved" value={`${cost.saved_pct.toFixed(0)}%`} />
            <Chip label="Latency" value={`${analysis.latency_ms} ms`} />
            {analysis.grounding.score != null && (
              <Chip label="Grounding" value={analysis.grounding.score.toFixed(2)} />
            )}
            <Chip label="Tokens" value={`${analysis.llm.total_tokens}`} />
            {analysis.compression && (
              <Chip
                label="Compression"
                value={
                  analysis.compression.executed === false ||
                  analysis.compression.skipped === true
                    ? "Skipped"
                    : `−${((1 - analysis.compression.ratio) * 100).toFixed(0)}%`
                }
              />
            )}
            {analysis.retrieval && (
              <Chip label="Confidence" value={analysis.retrieval.confidence.toFixed(2)} />
            )}
          </div>

          {/* Detail rows */}
          <div className="space-y-1.5 text-xs text-muted">
            {analysis.cache.hit && (
              <p>
                Cache hit — {((analysis.cache.similarity ?? 0) * 100).toFixed(1)}% similar to
                “{analysis.cache.cached_query}” (age {analysis.cache.age_seconds}s). No LLM call
                was made.
              </p>
            )}
            {analysis.complexity && (
              <p>
                <span className="text-faint">Complexity:</span>{" "}
                {analysis.complexity.score.toFixed(2)} ({analysis.complexity.reasoning_level}) —{" "}
                {analysis.complexity.reasons.join(", ")}
              </p>
            )}
            {analysis.retrieval && (
              <p>
                <span className="text-faint">Retrieval:</span>{" "}
                {analysis.retrieval.corpus_size} chunks searched,{" "}
                {analysis.retrieval.reranked} reranked,{" "}
                {analysis.retrieval.selected ?? analysis.retrieval.reranked} used (vector{" "}
                {analysis.retrieval.vector_candidates} + BM25{" "}
                {analysis.retrieval.bm25_candidates} → fused)
              </p>
            )}
            {analysis.routing && (
              <p>
                <span className="text-faint">Routing:</span> {analysis.routing.selected_model} (
                {analysis.routing.tier}) — {analysis.routing.reasons.join("; ")}
              </p>
            )}
            {analysis.escalation?.occurred && (
              <p className="text-warning">
                Escalation: {analysis.escalation.path.join(" → ")}
              </p>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
