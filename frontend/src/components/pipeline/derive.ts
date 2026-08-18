/** Derives live 3D pipeline state from the real backend event stream. */

import type { Analysis, StreamEvent } from "@/lib/api";
import type { NodeState } from "@/components/pipeline/graph";

const TIER_NODE: Record<string, string> = { small: "small_llm", medium: "medium_llm", large: "large_llm" };

export interface DerivedPipeline {
  nodeStates: Record<string, NodeState>;
  nodeMeta: Record<string, Record<string, unknown>>;
  timeline: { label: string; elapsed_ms: number; status: string; stage: string }[];
  running: boolean;
  analysis: Analysis | null;
}

export function derivePipeline(events: StreamEvent[]): DerivedPipeline {
  const states: Record<string, NodeState> = {};
  const meta: Record<string, Record<string, unknown>> = {};
  const timeline: DerivedPipeline["timeline"] = [];
  let tierNode = "small_llm";
  let finalAnalysis: Analysis | null = null;
  let done = false;

  const set = (id: string, s: NodeState) => {
    states[id] = s;
  };

  for (const ev of events) {
    const type = ev.event_type;
    const m = (ev as { metadata?: Record<string, unknown> }).metadata ?? {};
    const stage = (ev as { stage?: string }).stage;
    const elapsed = (ev as { elapsed_ms?: number }).elapsed_ms;
    if (stage && elapsed != null) {
      timeline.push({
        label: type,
        elapsed_ms: elapsed,
        status: (ev as { status?: string }).status ?? "",
        stage,
      });
    }
    switch (type) {
      case "QUERY_RECEIVED":
        set("user_query", "completed");
        break;
      case "CACHE_CHECK_STARTED":
        set("semantic_cache", "processing");
        break;
      case "CACHE_HIT":
        set("semantic_cache", "completed");
        meta["semantic_cache"] = m;
        break;
      case "CACHE_MISS":
        set("semantic_cache", "completed");
        break;
      case "QUERY_ANALYSIS_STARTED":
        set("query_analyzer", "processing");
        break;
      case "QUERY_ANALYSIS_COMPLETED":
        set("query_analyzer", "completed");
        meta["query_analyzer"] = m;
        break;
      case "RETRIEVAL_STARTED":
        set("hybrid_retrieval", "processing");
        set("vector_db", "processing");
        set("bm25", "processing");
        break;
      case "RETRIEVAL_COMPLETED":
        set("hybrid_retrieval", "completed");
        set("vector_db", "completed");
        set("bm25", "completed");
        meta["hybrid_retrieval"] = m;
        break;
      case "RERANKING_COMPLETED":
        set("reranker", "completed");
        meta["reranker"] = m;
        break;
      case "ADAPTIVE_RETRIEVAL_COMPLETED":
        set("adaptive_retrieval", "completed");
        meta["adaptive_retrieval"] = m;
        break;
      case "COMPRESSION_STARTED":
        set("context_compressor", "processing");
        break;
      case "COMPRESSION_COMPLETED":
        set("context_compressor", "completed");
        meta["context_compressor"] = m;
        break;
      case "ROUTING_STARTED":
        set("cost_quality_router", "processing");
        break;
      case "ROUTING_DECISION":
        set("cost_quality_router", "completed");
        meta["cost_quality_router"] = m;
        tierNode = TIER_NODE[(m.tier as string) ?? "small"] ?? "small_llm";
        break;
      case "LLM_REQUEST_STARTED":
        set(tierNode, "processing");
        meta[tierNode] = m;
        break;
      case "LLM_REQUEST_COMPLETED":
        set(tierNode, "completed");
        meta[tierNode] = { ...meta[tierNode], ...m };
        break;
      case "GROUNDING_STARTED":
        set("grounding_validator", "processing");
        break;
      case "GROUNDING_COMPLETED":
        set("grounding_validator", (m.verdict as boolean) === false ? "failed" : "completed");
        meta["grounding_validator"] = m;
        break;
      case "ESCALATION_STARTED":
        set("escalation", "processing");
        set("grounding_validator", "failed");
        meta["escalation"] = m;
        break;
      case "ESCALATION_COMPLETED":
        set("escalation", "escalated");
        tierNode = "large_llm";
        break;
      case "ANSWER_READY":
        set("final_answer", "completed");
        break;
      case "final":
        finalAnalysis = (ev as { analysis: Analysis }).analysis;
        done = true;
        break;
      case "persisted":
      case "error":
        done = true;
        break;
    }
  }

  // Snap to the authoritative node states from the final analysis.
  if (finalAnalysis?.node_states) {
    for (const [id, s] of Object.entries(finalAnalysis.node_states)) {
      states[id] = s as NodeState;
    }
  }

  return {
    nodeStates: states,
    nodeMeta: meta,
    timeline,
    running: events.length > 0 && !done,
    analysis: finalAnalysis,
  };
}
