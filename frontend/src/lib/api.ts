/**
 * Typed client for the NineNine backend API.
 *
 * Wraps fetch, unwraps the backend's standard response envelope
 * ({ status, message, data } / { status, message, error, details }), and raises
 * a typed ApiError carrying the server's friendly message on failure.
 */

const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "") ?? "http://localhost:8000";

const TOKEN_KEY = "ninenine_token";

// ---- Envelope + domain types (mirror backend schemas) ----
export interface ApiEnvelope<T> {
  status: string;
  message: string;
  data: T | null;
}

export interface ErrorEnvelope {
  status: string;
  message: string;
  error: string;
  details?: unknown;
}

export interface UserPublic {
  id: string;
  email: string;
  full_name: string | null;
  is_active: boolean;
  is_superuser: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in_minutes: number;
}

export interface MetricsOverview {
  generated_at: string;
  telemetry_available: boolean;
  totals: {
    total_queries: number;
    total_llm_calls: number;
    llm_calls_avoided: number;
    total_tokens: number;
    input_tokens: number;
    output_tokens: number;
    tokens_saved: number;
  };
  cost: {
    total_cost_usd: number;
    baseline_cost_usd: number;
    cost_saved_usd: number;
    savings_pct: number;
    avg_cost_per_query_usd: number;
    attribution: Record<string, number>;
  };
  models: {
    model_distribution: Record<string, number>;
    provider_distribution: Record<string, number>;
    local: number;
    cloud: number;
    escalation_rate: number;
  };
  cache: { hit_rate: number; misses: number; calls_avoided: number };
  retrieval: { avg_selected_chunks: number | null; avg_confidence: number | null };
  compression: { tokens_before: number; tokens_after: number; ratio: number | null };
  quality: {
    avg_grounding_score: number | null;
    avg_citation_coverage: number | null;
    avg_latency_ms: number | null;
  };
}

export interface ModelAnalyticsRow {
  model: string;
  provider: string | null;
  is_local: boolean;
  queries: number;
  avg_cost_usd: number;
  avg_latency_ms: number;
  avg_grounding: number | null;
  escalation_rate: number;
}

export interface ModelInfo {
  id: string;
  provider: string;
  model_name: string;
  display_name: string;
  tier: string;
  input_price_per_1k: number;
  output_price_per_1k: number;
  context_window: number;
  capability_rank: number;
  is_local: boolean;
  avg_latency_ms: number | null;
  enabled: boolean;
  endpoint_configured: boolean;
}

export interface BudgetState {
  enabled: boolean;
  daily_budget_usd: number;
  monthly_budget_usd: number;
  daily_spend_usd: number;
  monthly_spend_usd: number;
  daily_utilization: number;
  monthly_utilization: number;
  projected_monthly_usd: number;
  at_risk: boolean;
}

export interface SimulatorResult {
  is_projection: boolean;
  assumptions: Record<string, unknown>;
  systems: Record<string, { per_query_usd: number; daily_usd: number; monthly_usd: number; annual_usd: number }>;
  projected_savings: { vs_direct_llm_monthly_usd: number; vs_standard_rag_monthly_usd: number; vs_direct_llm_pct: number };
}

export interface EvaluationRunSummary {
  id: string;
  name: string;
  variant: string;
  benchmark: string;
  forced_model: string | null;
  status: string;
  total_questions: number;
  aggregates: Record<string, number | null> | null;
  knowledge_base_id: string;
  created_at: string;
}

export class ApiError extends Error {
  status: number;
  code: string;
  details?: unknown;
  constructor(status: number, message: string, code: string, details?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

// ---- Token storage (client-only) ----
export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string): void {
  if (typeof window !== "undefined") window.localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken(): void {
  if (typeof window !== "undefined") window.localStorage.removeItem(TOKEN_KEY);
}

// ---- Core request ----
async function request<T>(
  path: string,
  options: { method?: string; body?: unknown; auth?: boolean } = {},
): Promise<T> {
  const { method = "GET", body, auth = false } = options;
  const headers: Record<string, string> = { "Content-Type": "application/json" };

  if (auth) {
    const token = getToken();
    if (token) headers["Authorization"] = `Bearer ${token}`;
  }

  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "Cannot reach the server. Is the backend running?", "network_error");
  }

  const payload = (await res.json().catch(() => null)) as
    | ApiEnvelope<T>
    | ErrorEnvelope
    | null;

  if (!res.ok) {
    const err = payload as ErrorEnvelope | null;
    throw new ApiError(
      res.status,
      err?.message ?? `Request failed (${res.status})`,
      err?.error ?? "http_error",
      err?.details,
    );
  }

  return (payload as ApiEnvelope<T>)?.data as T;
}

async function uploadFile<T>(path: string, file: File): Promise<T> {
  const headers: Record<string, string> = {};
  const token = getToken();
  if (token) headers["Authorization"] = `Bearer ${token}`;

  const form = new FormData();
  form.append("file", file);

  let res: Response;
  try {
    // Note: do NOT set Content-Type; the browser sets the multipart boundary.
    res = await fetch(`${API_BASE}${path}`, { method: "POST", headers, body: form });
  } catch {
    throw new ApiError(0, "Cannot reach the server. Is the backend running?", "network_error");
  }

  const payload = (await res.json().catch(() => null)) as
    | ApiEnvelope<T>
    | ErrorEnvelope
    | null;

  if (!res.ok) {
    const err = payload as ErrorEnvelope | null;
    throw new ApiError(
      res.status,
      err?.message ?? `Upload failed (${res.status})`,
      err?.error ?? "http_error",
      err?.details,
    );
  }
  return (payload as ApiEnvelope<T>)?.data as T;
}

// ---- Knowledge base / document domain types ----
export type ProcessingStatus = "uploaded" | "processing" | "completed" | "failed";

export interface KnowledgeBase {
  id: string;
  name: string;
  description: string | null;
  document_count: number;
  created_at: string;
  updated_at: string;
}

export interface DocumentSummary {
  id: string;
  knowledge_base_id: string;
  filename: string;
  content_type: string;
  file_extension: string;
  size_bytes: number;
  status: ProcessingStatus;
  error_message: string | null;
  chunk_count: number;
  embedding_model: string | null;
  created_at: string;
  updated_at: string;
}

export interface DocumentVersionInfo {
  id: string;
  version_number: number;
  is_current: boolean;
  status: ProcessingStatus;
  extracted_char_count: number;
  chunk_count: number;
  embedding_model: string | null;
  error_message: string | null;
  created_at: string;
}

export interface DocumentDetail extends DocumentSummary {
  versions: DocumentVersionInfo[];
}

// ---- Chat / RAG types ----
export interface Conversation {
  id: string;
  knowledge_base_id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface Citation {
  index: number;
  chunk_id: string;
  document_id: string;
  filename: string;
  page_number: number | null;
  chunk_index: number;
  snippet: string;
  score: number;
}

// The full "NineNine Analysis" — every field originates from real execution.
export interface Analysis {
  request_id?: string;
  cache: { hit: boolean; enabled?: boolean; similarity?: number; cached_query?: string; age_seconds?: number; hit_count?: number };
  complexity?: { score: number; reasoning_level: string; ambiguity: number; recommended_tier: string; reasons: string[] };
  retrieval?: { corpus_size: number; vector_candidates: number; bm25_candidates: number; fused_candidates: number; reranked: number; selected?: number; confidence: number };
  adaptive?: Record<string, number>;
  compression?: { enabled: boolean; executed?: boolean; skipped?: boolean; reason?: string | null; tokens_before: number; tokens_after: number; ratio: number };
  routing?: { selected_model: string; tier: string; reasons: string[]; alternatives: { tier: string; model: string; capability_rank: number; selected: boolean }[] };
  llm: { provider: string | null; model: string | null; prompt_tokens: number; completion_tokens: number; total_tokens: number };
  grounding: { score: number | null; verdict: boolean | null; supported_sentences?: number; total_sentences?: number; citation_coverage?: number; is_refusal?: boolean };
  cost: { actual_usd: number; baseline_usd: number; saved_usd: number; saved_pct: number };
  escalation: { occurred: boolean; attempts: number; path: string[] };
  latency_ms: number;
  node_states: Record<string, string>;
  trace?: {
    stage: string;
    event_type: string;
    status: string;
    ts: string;
    elapsed_ms: number;
    duration_ms?: number;
    event_id?: string;
    seq?: number;
    metadata: Record<string, unknown>;
  }[];
  citations: Citation[];
}

export interface ChatMessageRecord {
  id: string;
  role: "user" | "assistant";
  content: string;
  model: string | null;
  total_tokens: number | null;
  cost_usd: number | null;
  grounding_score: number | null;
  cache_hit: boolean | null;
  analysis: Analysis | null;
  created_at: string;
}

export interface ConversationDetail extends Conversation {
  messages: ChatMessageRecord[];
}

// A streaming event from the SSE endpoint.
export type StreamEvent =
  | { event_type: "token"; text: string }
  | { event_type: "reset" }
  | { event_type: "final"; answer: string; analysis: Analysis }
  | { event_type: "persisted"; message_id: string }
  | { event_type: "error"; message: string }
  | {
      event_type: string;
      stage?: string;
      status?: string;
      metadata?: Record<string, unknown>;
      ts?: string;
      elapsed_ms?: number;
      duration_ms?: number;
      event_id?: string;
      seq?: number;
    };

// ---- Endpoint helpers ----
export const api = {
  register: (email: string, password: string, fullName?: string) =>
    request<UserPublic>("/api/v1/auth/register", {
      method: "POST",
      body: { email, password, full_name: fullName || null },
    }),

  login: (email: string, password: string) =>
    request<TokenResponse>("/api/v1/auth/login", {
      method: "POST",
      body: { email, password },
    }),

  logout: () => request<{ revoked: boolean }>("/api/v1/auth/logout", { method: "POST", auth: true }),

  me: () => request<UserPublic>("/api/v1/auth/me", { auth: true }),

  metricsOverview: () => request<MetricsOverview>("/api/v1/metrics/overview", { auth: true }),

  // ---- Knowledge bases ----
  listKnowledgeBases: () =>
    request<KnowledgeBase[]>("/api/v1/knowledge-bases", { auth: true }),

  createKnowledgeBase: (name: string, description?: string) =>
    request<KnowledgeBase>("/api/v1/knowledge-bases", {
      method: "POST",
      auth: true,
      body: { name, description: description || null },
    }),

  getKnowledgeBase: (id: string) =>
    request<KnowledgeBase>(`/api/v1/knowledge-bases/${id}`, { auth: true }),

  updateKnowledgeBase: (id: string, patch: { name?: string; description?: string }) =>
    request<KnowledgeBase>(`/api/v1/knowledge-bases/${id}`, {
      method: "PATCH",
      auth: true,
      body: patch,
    }),

  deleteKnowledgeBase: (id: string) =>
    request<{ id: string }>(`/api/v1/knowledge-bases/${id}`, {
      method: "DELETE",
      auth: true,
    }),

  // ---- Documents ----
  listDocuments: (kbId: string) =>
    request<DocumentSummary[]>(`/api/v1/knowledge-bases/${kbId}/documents`, {
      auth: true,
    }),

  uploadDocument: (kbId: string, file: File) =>
    uploadFile<DocumentSummary>(`/api/v1/knowledge-bases/${kbId}/documents`, file),

  getDocument: (docId: string) =>
    request<DocumentDetail>(`/api/v1/documents/${docId}`, { auth: true }),

  deleteDocument: (docId: string) =>
    request<{ id: string }>(`/api/v1/documents/${docId}`, {
      method: "DELETE",
      auth: true,
    }),

  reprocessDocument: (docId: string) =>
    request<DocumentSummary>(`/api/v1/documents/${docId}/reprocess`, {
      method: "POST",
      auth: true,
    }),

  // ---- Conversations ----
  listConversations: (kbId: string) =>
    request<Conversation[]>(`/api/v1/knowledge-bases/${kbId}/conversations`, { auth: true }),

  createConversation: (kbId: string, title?: string) =>
    request<Conversation>(`/api/v1/knowledge-bases/${kbId}/conversations`, {
      method: "POST",
      auth: true,
      body: { title: title || null },
    }),

  getConversation: (convId: string) =>
    request<ConversationDetail>(`/api/v1/conversations/${convId}`, { auth: true }),

  deleteConversation: (convId: string) =>
    request<{ id: string }>(`/api/v1/conversations/${convId}`, {
      method: "DELETE",
      auth: true,
    }),

  // ---- Phase 4: analytics / models / budget / simulator / evaluation ----
  modelAnalytics: () => request<ModelAnalyticsRow[]>("/api/v1/metrics/models", { auth: true }),
  budgetStatus: () => request<BudgetState>("/api/v1/metrics/budget", { auth: true }),

  listModels: () => request<ModelInfo[]>("/api/v1/models", { auth: true }),
  updateModel: (id: string, enabled: boolean) =>
    request<ModelInfo>(`/api/v1/models/${id}`, { method: "PATCH", auth: true, body: { enabled } }),

  getBudget: () =>
    request<{ config: Record<string, number | boolean>; state: BudgetState }>("/api/v1/budget", {
      auth: true,
    }),
  updateBudget: (patch: Record<string, number | boolean>) =>
    request<{ config: Record<string, number | boolean>; state: BudgetState }>("/api/v1/budget", {
      method: "PUT",
      auth: true,
      body: patch,
    }),

  simulate: (input: Record<string, unknown>) =>
    request<SimulatorResult>("/api/v1/simulator/estimate", {
      method: "POST",
      auth: true,
      body: input,
    }),

  listBenchmarks: () =>
    request<{ key: string; name: string; description: string; categories: string[]; total_questions: number }[]>(
      "/api/v1/evaluation/benchmarks",
      { auth: true },
    ),
  listVariants: () =>
    request<{ key: string; name: string; category: string }[]>("/api/v1/evaluation/variants", { auth: true }),
  createEvaluationRun: (body: {
    knowledge_base_id: string;
    name: string;
    variant: string;
    benchmark?: string;
    forced_model?: string;
  }) => request<EvaluationRunSummary>("/api/v1/evaluation/runs", { method: "POST", auth: true, body }),
  listEvaluationRuns: () => request<EvaluationRunSummary[]>("/api/v1/evaluation/runs", { auth: true }),
  getEvaluationRun: (id: string) =>
    request<EvaluationRunSummary & { results: Record<string, unknown>[] }>(`/api/v1/evaluation/runs/${id}`, {
      auth: true,
    }),
  deleteEvaluationRun: (id: string) =>
    request<{ id: string }>(`/api/v1/evaluation/runs/${id}`, { method: "DELETE", auth: true }),

  embeddingMap: (kbId: string) =>
    request<{ points: EmbeddingMapPoint[]; query_point: null }>(
      `/api/v1/knowledge-bases/${kbId}/embedding-map`,
      { auth: true },
    ),
  embeddingMapQuery: (kbId: string, query: string) =>
    request<{ points: EmbeddingMapPoint[]; query_point: { x: number; y: number; z: number } | null; retrieved: string[] }>(
      `/api/v1/knowledge-bases/${kbId}/embedding-map/query`,
      { method: "POST", auth: true, body: { query } },
    ),
};

export interface EmbeddingMapPoint {
  chunk_id: string;
  document_id: string;
  filename: string;
  page_number: number | null;
  chunk_index: number;
  snippet: string;
  x: number;
  y: number;
  z: number;
  retrieved: boolean;
}

/**
 * Stream a query over SSE. Calls `onEvent` for every parsed event. Uses fetch
 * (not EventSource) so the Authorization header can be sent with a POST body.
 */
export async function streamQuery(
  convId: string,
  query: string,
  onEvent: (event: StreamEvent) => void,
): Promise<void> {
  const token = getToken();
  const res = await fetch(`${API_BASE}/api/v1/conversations/${convId}/stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({ query }),
  });
  if (!res.ok || !res.body) {
    throw new ApiError(res.status, `Streaming failed (${res.status})`, "stream_error");
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const chunks = buffer.split("\n\n");
    buffer = chunks.pop() ?? "";
    for (const chunk of chunks) {
      const line = chunk.trim();
      if (!line.startsWith("data:")) continue;
      try {
        onEvent(JSON.parse(line.slice(5).trim()) as StreamEvent);
      } catch {
        // ignore malformed keepalive lines
      }
    }
  }
}
