/** Static graph for the 3D AI pipeline. Node ids match the backend node_states. */

export type NodeState = "idle" | "processing" | "completed" | "skipped" | "failed" | "escalated";

export interface PipeNode {
  id: string;
  label: string;
  pos: [number, number, number];
  group?: "llm";
}

export const NODES: PipeNode[] = [
  { id: "user_query", label: "Query", pos: [-9, 0, 0] },
  { id: "semantic_cache", label: "Cache", pos: [-7, 0, 0] },
  { id: "query_analyzer", label: "Analyze", pos: [-5, 0, 0] },
  { id: "vector_db", label: "Vector", pos: [-3.5, 1.7, 0] },
  { id: "bm25", label: "BM25", pos: [-3.5, -1.7, 0] },
  { id: "hybrid_retrieval", label: "Retrieval", pos: [-2, 0, 0] },
  { id: "reranker", label: "Rerank", pos: [-0.5, 0, 0] },
  { id: "adaptive_retrieval", label: "Adaptive", pos: [1, 0, 0] },
  { id: "context_compressor", label: "Compress", pos: [2.5, 0, 0] },
  { id: "cost_quality_router", label: "Router", pos: [4, 0, 0] },
  { id: "small_llm", label: "Small", pos: [5.9, 1.9, 0], group: "llm" },
  { id: "medium_llm", label: "Medium", pos: [5.9, 0.5, 0], group: "llm" },
  { id: "large_llm", label: "Large", pos: [5.9, -0.9, 0], group: "llm" },
  { id: "escalation", label: "Escalate", pos: [5.9, -2.4, 0] },
  { id: "grounding_validator", label: "Ground", pos: [7.7, 0, 0] },
  { id: "final_answer", label: "Answer", pos: [9.2, 0, 0] },
];

export const EDGES: [string, string][] = [
  ["user_query", "semantic_cache"],
  ["semantic_cache", "query_analyzer"],
  ["semantic_cache", "final_answer"], // cache-hit shortcut
  ["query_analyzer", "vector_db"],
  ["query_analyzer", "bm25"],
  ["vector_db", "hybrid_retrieval"],
  ["bm25", "hybrid_retrieval"],
  ["hybrid_retrieval", "reranker"],
  ["reranker", "adaptive_retrieval"],
  ["adaptive_retrieval", "context_compressor"],
  ["context_compressor", "cost_quality_router"],
  ["cost_quality_router", "small_llm"],
  ["cost_quality_router", "medium_llm"],
  ["cost_quality_router", "large_llm"],
  ["small_llm", "grounding_validator"],
  ["medium_llm", "grounding_validator"],
  ["large_llm", "grounding_validator"],
  ["grounding_validator", "escalation"],
  ["escalation", "large_llm"],
  ["grounding_validator", "final_answer"],
];

export const NODE_BY_ID: Record<string, PipeNode> = Object.fromEntries(NODES.map((n) => [n.id, n]));

export const STATE_COLOR: Record<NodeState, string> = {
  idle: "#232838",
  processing: "#22d3ee",
  completed: "#34d399",
  skipped: "#2a2f40",
  failed: "#f87171",
  escalated: "#fbbf24",
};

/** An edge is "active" (data flows) when its source completed and its target ran. */
export function isEdgeActive(from: string, to: string, states: Record<string, NodeState>): boolean {
  const s = states[from];
  const t = states[to];
  const ran = (x: NodeState | undefined) => x === "completed" || x === "processing" || x === "escalated";
  return ran(s) && ran(t);
}
