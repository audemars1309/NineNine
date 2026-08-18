# NineNine — Architecture

## Overview

NineNine is a full-stack, cost-aware Retrieval-Augmented Generation (RAG)
framework. For every query it decides — from real signals — how much to retrieve,
what context to keep, which model to use, and whether the answer is trustworthy,
then records exactly what it did.

```
Browser (Next.js / React / R3F)
   │  HTTP (REST)              │  SSE / WebSocket (observability)
   ▼                          ▼
FastAPI  ──►  NineNine Orchestrator
                 │
                 ├─ Semantic cache (Redis / in-memory)
                 ├─ Query complexity analyzer
                 ├─ Hybrid retrieval  ─► vector (pgvector) + BM25 ─► RRF fusion ─► rerank
                 ├─ Adaptive retrieval
                 ├─ Context compression
                 ├─ Cost-quality router ─► model registry (OpenAI / local)
                 ├─ LLM provider (per-model resolution)
                 ├─ Grounding verification ─► escalation
                 └─ Cost engine + telemetry
                        │
                        ▼
              PostgreSQL + pgvector
```

## Backend (`backend/`)

Layered, single-responsibility modules:

- `app/api/v1/routes/` — thin HTTP/WebSocket handlers (no business logic).
- `app/services/` — the pipeline: `orchestrator`, `retrieval/*`, `analysis/*`,
  `compression`, `cache/*`, `routing`, `grounding`, `cost_engine`,
  `budget_service`, `models_registry`, `llm/*`, `embeddings/*`, `evaluation/*`.
- `app/repositories/` — data access (ownership-scoped queries).
- `app/models/` — SQLAlchemy ORM; `alembic/` — migrations (0001–0004).

### The orchestrator

`NineNineOrchestrator.stream()` is the single source of truth. It yields an
ordered stream of **real** execution events (`QUERY_RECEIVED`, `CACHE_HIT/MISS`,
`RETRIEVAL_*`, `ROUTING_DECISION`, `LLM_REQUEST_*`, `GROUNDING_*`, `ESCALATION_*`,
`ANSWER_READY`) plus token deltas and a final analysis payload. Each event carries
`request_id`, `event_id`, `seq`, `stage`, `status`, `elapsed_ms`, and safe metadata.

The same generator powers non-streaming chat, SSE streaming chat, the WebSocket
observability channel, and evaluation runs — driven by a `PipelineOptions` object
so ablations toggle components against the identical pipeline.

### Multi-model routing

The router operates on a normalized `ModelConfig` list from a DB-backed registry
(`model_configurations`). Providers are resolved per model — OpenAI and any
OpenAI-compatible local server (Ollama/LM Studio/vLLM) — so no routing logic is
duplicated per provider. Routing considers complexity, retrieval confidence,
ambiguity, quality threshold, and budget state, preferring local/cheapest at the
required tier when the budget is at risk (never below the tier needed for
reliability).

### Telemetry & cost

`query_telemetry` is the single analytics source (chat + evaluation, tagged by
`source`). The cost engine computes actual vs. baseline cost and decomposes
savings into cache / adaptive-retrieval / compression / cheaper-model / local
components that reconstruct the total.

## Real-time observability

- **SSE** (`POST /conversations/{id}/stream`) streams events for chat.
- **WebSocket** (`/ws/query?token=…`) is an observability channel: the query runs
  in a background thread with its own DB session, so a client disconnect never
  interrupts AI execution — the answer is still persisted.
- The frontend derives live 3D node states and an accessible query-trace timeline
  from these real events. If a stage is skipped, it shows skipped; if the cache
  hits, downstream stages show skipped; escalation animates the real path.

## Frontend (`frontend/`)

Next.js (App Router) + React 19 + Tailwind v4. React Three Fiber powers the 3D
AI pipeline, the 3D knowledge map (real embeddings projected via PCA), and the 3D
cost-quality map (real evaluation aggregates). Recharts powers the analytics
dashboard. All 3D information is also available in normal DOM (labels, timeline,
tables) for accessibility; particle animation respects `prefers-reduced-motion`.

## Data model

`users`, `knowledge_bases`, `documents`, `document_versions`, `document_chunks`
(pgvector + HNSW), `conversations`, `messages`, `model_configurations`,
`query_telemetry`, `budgets`, `evaluation_runs`, `evaluation_results`. UUID PKs,
FK cascades, deliberate indexes, ownership columns.

## Resilience & degradation

- WebSocket/SSE failure never breaks AI execution.
- Redis unavailable → semantic cache degrades to in-memory.
- LLM/embedding failure → user-safe error; document processing marks failed
  atomically (no partial chunks).
- Unhandled errors return a generic envelope (no stack traces) with CORS headers.

## Database provider

DB-agnostic via `DATABASE_URL`. Local Docker Postgres+pgvector for development;
set `DATABASE_URL` to a Supabase connection string to use hosted Postgres — no
Supabase SDK coupling.

## Object storage

Original uploaded files (PDF/DOCX/TXT) are persisted through a small
storage-agnostic interface (`app/services/storage.py`): `SupabaseStorage`
(production — a private Supabase Storage bucket via the Storage REST API with the
service-role key, so files survive Render redeploys/restarts) or `InMemoryStorage`
(ephemeral, tests/offline). Selected by `STORAGE_BACKEND`. Text extraction reads
bytes from storage in-memory, so the RAG pipeline is decoupled from where files
live. Files are never persisted on the Render filesystem; the service-role key is
backend-only.
