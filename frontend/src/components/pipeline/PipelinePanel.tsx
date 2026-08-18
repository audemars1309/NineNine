"use client";

import dynamic from "next/dynamic";
import { useMemo, useState } from "react";

import { derivePipeline } from "@/components/pipeline/derive";
import { NODE_BY_ID, STATE_COLOR, type NodeState } from "@/components/pipeline/graph";
import type { StreamEvent } from "@/lib/api";

const PipelineCanvas = dynamic(() => import("@/components/pipeline/PipelineCanvas"), {
  ssr: false,
  loading: () => <div className="flex h-full items-center justify-center text-sm text-faint">Loading 3D…</div>,
});

const LEGEND: [NodeState, string][] = [
  ["completed", "Completed"],
  ["processing", "Processing"],
  ["skipped", "Skipped"],
  ["failed", "Failed"],
  ["escalated", "Escalated"],
];

function fmtValue(v: unknown): string {
  if (v == null) return "—";
  if (Array.isArray(v)) return v.map(fmtValue).join(", ");
  if (typeof v === "number") return Number.isInteger(v) ? String(v) : v.toFixed(4);
  if (typeof v === "object") return JSON.stringify(v);
  return String(v);
}

export function PipelinePanel({ events }: { events: StreamEvent[] }) {
  const { nodeStates, nodeMeta, timeline, running } = useMemo(() => derivePipeline(events), [events]);
  const [selected, setSelected] = useState<string | null>(null);

  const meta = selected ? nodeMeta[selected] : undefined;

  return (
    <div className="glass overflow-hidden rounded-2xl">
      <div className="grid lg:grid-cols-[1fr_280px]">
        {/* 3D canvas */}
        <div className="relative h-[340px] border-b border-border lg:border-b-0 lg:border-r">
          <PipelineCanvas nodeStates={nodeStates} running={running} onSelect={setSelected} />
          <div className="pointer-events-none absolute bottom-2 left-3 flex flex-wrap gap-2 text-[10px]">
            {LEGEND.map(([s, label]) => (
              <span key={s} className="flex items-center gap-1 text-muted">
                <span className="inline-block h-2 w-2 rounded-full" style={{ background: STATE_COLOR[s] }} />
                {label}
              </span>
            ))}
          </div>
          <div className="pointer-events-none absolute right-3 top-3 text-[10px] text-faint">
            {running ? "● live" : events.length ? "trace" : "idle"} · drag to orbit
          </div>
        </div>

        {/* Telemetry + accessible timeline */}
        <div className="max-h-[340px] overflow-y-auto p-4">
          {selected ? (
            <>
              <div className="mb-1 text-xs uppercase tracking-wide text-faint">Node</div>
              <div className="mb-3 font-medium">{NODE_BY_ID[selected]?.label ?? selected}</div>
              {meta && Object.keys(meta).length ? (
                <dl className="space-y-1.5 text-xs">
                  {Object.entries(meta)
                    .filter(([k]) => !["reasons", "alternatives"].includes(k))
                    .map(([k, v]) => (
                      <div key={k} className="flex justify-between gap-3">
                        <dt className="text-muted">{k.replace(/_/g, " ")}</dt>
                        <dd className="text-right tabular-nums">{fmtValue(v)}</dd>
                      </div>
                    ))}
                </dl>
              ) : (
                <p className="text-xs text-faint">
                  {nodeStates[selected] === "skipped" ? "This stage was skipped." : "No telemetry for this node."}
                </p>
              )}
              <button onClick={() => setSelected(null)} className="mt-3 text-xs text-accent-2 hover:underline">
                Show timeline
              </button>
            </>
          ) : (
            <>
              <div className="mb-2 text-xs uppercase tracking-wide text-faint">Query trace</div>
              {timeline.length === 0 ? (
                <p className="text-xs text-faint">Run a query to see the live execution trace.</p>
              ) : (
                <ol className="space-y-1 text-xs">
                  {timeline.map((t, i) => (
                    <li key={i} className="flex justify-between gap-2">
                      <span className={t.status === "failed" ? "text-danger" : "text-muted"}>
                        {t.label.toLowerCase().replace(/_/g, " ")}
                      </span>
                      <span className="tabular-nums text-faint">{t.elapsed_ms.toFixed(0)}ms</span>
                    </li>
                  ))}
                </ol>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
