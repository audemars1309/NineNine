# NineNine

**Intelligent Cost-Aware RAG Framework for Efficient and Reliable LLM Applications**

> Optimize Every AI Query.

NineNine is a full-stack platform that minimizes the monetary and computational
cost of answering LLM-powered queries while holding a defined quality and
grounding threshold. It is an intelligent optimization layer around
Retrieval-Augmented Generation — semantic caching, adaptive retrieval, context
compression, cost-quality model routing, grounding verification, and real-time
observability - not just a chatbot.

The guiding rule of the project: **the frontend shows what the backend actually
did.** No fabricated cost, tokens, routing, retrieval, or events.

---

## Status

**All phases complete — release candidate.**

| Phase | Scope | State |
|------:|-------|-------|
| 1 | Monorepo, FastAPI + Next.js, auth, migrations, dashboard | ✅ Done |
| 2 | Knowledge bases, documents, chunking, embeddings (pgvector) | ✅ Done |
| 3 | Full RAG + intelligence: hybrid retrieval, BM25, rerank, semantic cache, adaptive retrieval, compression, cost-quality routing, grounding, escalation, citations, streaming chat | ✅ Done |
| 4 | Multi-model (cloud + local) registry, budget-aware routing, cost engine + savings attribution, telemetry, analytics dashboard, cost simulator, evaluation lab (ablations + baselines) | ✅ Done |
| 5–7 | Real-time WebSocket observability, live 3D AI pipeline (event-driven), 3D knowledge map, 3D cost-quality map, query replay, premium landing, security hardening, docs, release | ✅ Done |

See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) and [`docs/EVALUATION.md`](docs/EVALUATION.md).

See the master specification for the full roadmap.

---

## Architecture

```
Next.js / React frontend  ──HTTP/WS──▶  FastAPI backend  ──▶  NineNine orchestrator
                                             │                     (cache, retrieval,
                                             ▼                      routing, verify)
                                   PostgreSQL + pgvector
                                        Redis (cache)
```

- **Frontend** — Next.js 16 (App Router), React 19, TypeScript, Tailwind v4.
- **Backend** — FastAPI, SQLAlchemy 2.0 (sync) + psycopg 3, Alembic, Pydantic v2.
- **Data** — PostgreSQL 16 with pgvector, Redis 7 (via Docker Compose, or Supabase — see below).
- **LLM** — OpenAI (model tiers for the cost-quality router; wired in Phase 3).
- **Embeddings** — OpenAI `text-embedding-3-small` via a provider abstraction
  (`EMBEDDING_PROVIDER=openai|fake`); the `fake` deterministic provider runs the
  full pipeline offline for tests/local dev without a key.

### Ingestion pipeline (Phase 2)

`upload → validate (type/size) → store → extract (PDF/DOCX/TXT) → normalize →
chunk (overlapping, with page/offset metadata) → embed → store chunks + vectors
in pgvector → status`. Processing runs as a background task; the UI polls an
honest status (uploaded → processing → completed/failed). Documents are strictly
scoped to their owner — an id from the client never grants access on its own.

### Hosted Postgres (Supabase, optional)

The backend is DB-agnostic and talks to Postgres+pgvector solely through
`DATABASE_URL`. To use Supabase instead of local Docker, point `DATABASE_URL` at
your Supabase connection string (`...supabase.co:5432/postgres?sslmode=require`)
and run `alembic upgrade head`. No Supabase-specific SDK or coupling is used.

Repository layout:

```
NineNine/
├─ backend/         FastAPI app, models, migrations, tests
├─ frontend/        Next.js app
├─ scripts/         infra bootstrap (init-db.sql)
├─ docker-compose.yml
├─ .env.example
└─ README.md
```

---

## Prerequisites

- **Docker Desktop** (for Postgres + Redis)
- **Python 3.11+**
- **Node.js 20+**

---

## Setup

### 1. Environment

```bash
cp .env.example .env
# generate a strong JWT secret:
python -c "import secrets; print(secrets.token_urlsafe(48))"
# paste it into JWT_SECRET_KEY in .env, and add OPENAI_API_KEY (needed from Phase 3)
```

### 2. Infrastructure (Postgres + Redis)

```bash
docker compose up -d
docker compose ps          # both services should be healthy
```

### 3. Backend

```bash
cd backend
python -m venv .venv
# Windows:  .venv\Scripts\activate     |  macOS/Linux:  source .venv/bin/activate
pip install -r requirements-dev.txt
alembic upgrade head        # create tables (requires Docker Postgres running)
uvicorn app.main:app --reload --port 8000
```

Backend runs at `http://localhost:8000` — docs at `/docs`.

### 4. Frontend

```bash
cd frontend
npm install
npm run dev
```

Frontend runs at `http://localhost:3000`.

---

## Verify

```bash
# Backend quality gates
cd backend
.venv/Scripts/python -m pytest        # (Windows path; use .venv/bin/python elsewhere)
.venv/Scripts/python -m ruff check app tests
.venv/Scripts/python -m mypy app

# Frontend quality gates
cd frontend
npm run lint
npx tsc --noEmit
npm run build
```

The auth flow (register → login → `/me`) is covered end-to-end by the backend
test suite against an in-memory SQLite database, so it is verifiable without
Docker. With Docker up and migrations applied, the same flow works live from the
browser at `/register`.

---

## Feature tour

- **Chat** (`/knowledge-bases/{id}/chat`) — streamed, grounded answers with
  citations and an expandable **NineNine Analysis** (cache path, retrieval,
  compression, routing reason, grounding, cost vs. baseline). A **live 3D pipeline**
  lights up per real backend event; **Replay in 3D** re-plays a past query's
  recorded trace.
- **3D knowledge map** (`/knowledge-bases/{id}/map`) — real chunk embeddings
  projected to 3D; a query highlights the chunks retrieval actually selects.
- **Dashboard** (`/dashboard`) — real cost/token/model/quality analytics with charts.
- **Models** (`/models`) — the configurable registry (cloud + local), no secrets.
- **Simulator** (`/simulator`) — projected Direct LLM vs Standard RAG vs NineNine.
- **Evaluation Lab** (`/evaluation`) — baselines, ablations, single-model runs, and
  a 3D cost·quality·latency plot of measured results.

## Demo flow

1. Register → create a knowledge base → upload a PDF/DOCX/TXT.
2. Ask a simple question — watch cache-miss → retrieval → cheap model → grounding
   → answer, with real cost/savings.
3. Ask it again — semantic **cache hit**, no LLM call.
4. Ask a complex/multi-document question — reranking, compression, stronger model.
5. Open the **Evaluation Lab** — run Direct LLM vs Standard RAG vs Full NineNine and
   compare measured cost, tokens, latency, grounding, and savings.

## Security notes

- Secrets live in `.env` (gitignored). `.env.example` documents every variable
  with safe placeholders. OpenAI, database, and local-model credentials are
  backend-only and never exposed to the frontend.
- Passwords are bcrypt-hashed; auth uses JWT bearer tokens; the WebSocket channel
  authenticates via a short-lived token.
- Every knowledge base, document, conversation, evaluation, budget, and telemetry
  row is ownership-scoped — a foreign id returns 404, never another user's data.
- Uploads are validated (type + size) on the backend; errors return a generic
  envelope with no stack traces.
