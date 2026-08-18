"use client";

import dynamic from "next/dynamic";

const PipelineCanvas = dynamic(() => import("@/components/pipeline/PipelineCanvas"), {
  ssr: false,
  loading: () => <div className="flex h-full items-center justify-center text-sm text-faint">Loading 3D…</div>,
});

/**
 * Interactive architecture preview for the landing page. Renders the pipeline in
 * structural mode (not claiming any query executed) — the live, event-driven
 * version runs inside the app.
 */
export function LandingPipeline() {
  return (
    <div className="h-[360px] w-full">
      <PipelineCanvas nodeStates={{}} running={false} structural />
    </div>
  );
}
