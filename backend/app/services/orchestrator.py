"""NineNine orchestrator.

Runs a query through the full pipeline and yields a real, ordered stream of
execution events plus token deltas, ending with a final analysis payload. The
same generator powers streaming chat, non-streaming chat, and evaluation runs, so
there is one source of truth for behaviour and telemetry.

Phase 4: routes across all enabled models (cloud + local) via the DB registry, is
budget-aware, computes cost + savings attribution via the cost engine, records a
QueryTelemetry row, and accepts PipelineOptions so evaluation ablations can toggle
individual components against the exact same pipeline.
"""

from __future__ import annotations

import datetime as dt
import time
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logging import get_logger
from app.models.document import Document
from app.models.telemetry import QueryTelemetry
from app.repositories.document_repository import DocumentRepository
from app.services.analysis.adaptive import select_adaptive
from app.services.analysis.complexity import analyze_complexity
from app.services.budget_service import compute_budget_state
from app.services.cache.base import SemanticCache
from app.services.compression import compress_context
from app.services.cost_engine import cache_hit_cost, compute_cost
from app.services.embeddings.base import EmbeddingProvider
from app.services.escalation import decide_escalation
from app.services.grounding import verify_grounding
from app.services.llm.base import (
    ChatMessage,
    LLMProvider,
    StreamDelta,
    StreamUsage,
    estimate_tokens,
)
from app.services.llm.factory import resolve_llm_provider
from app.services.models_registry import (
    ModelConfig,
    get_enabled_models,
    get_model_by_name,
    most_capable,
    next_tier_up,
)
from app.services.retrieval.hybrid import HybridRetriever, ScoredChunk
from app.services.routing import RoutingDecision, route

logger = get_logger("ninenine.orchestrator")

_SYSTEM_PROMPT = (
    "You are NineNine, a retrieval-augmented assistant. Answer the user's question "
    "using ONLY the provided context passages. Cite the passages you use with "
    "bracketed numbers like [1], [2]. If the context does not contain enough "
    "information, say you could not find enough information in the provided "
    "documents. Be concise and accurate."
)

_ALL_NODES = [
    "semantic_cache", "query_analyzer", "hybrid_retrieval", "vector_db", "bm25",
    "reranker", "adaptive_retrieval", "context_compressor", "cost_quality_router",
    "small_llm", "medium_llm", "large_llm", "grounding_validator", "escalation",
    "final_answer",
]
_TIER_NODE = {"small": "small_llm", "medium": "medium_llm", "large": "large_llm"}


@dataclass
class PipelineOptions:
    """Toggles for the pipeline (chat uses defaults; evaluation ablations vary)."""

    cache_enabled: bool = True
    retrieval_enabled: bool = True
    adaptive_enabled: bool = True
    compression_enabled: bool = True
    routing_enabled: bool = True
    verification_enabled: bool = True
    escalation_enabled: bool = True
    forced_model: str | None = None
    # When True (chat), the orchestrator may skip stages that are provably
    # unnecessary for a given query (e.g. compression on a compact, high-confidence
    # context). Evaluation sets this False so ablations execute deterministically.
    adaptive_pipeline: bool = True

    @classmethod
    def from_settings(cls) -> PipelineOptions:
        return cls(
            cache_enabled=settings.cache_enabled,
            compression_enabled=settings.compression_enabled,
        )


def _now() -> str:
    return dt.datetime.now(dt.UTC).isoformat()


@dataclass
class _Passage:
    text: str
    source: ScoredChunk


class NineNineOrchestrator:
    def __init__(
        self,
        session: Session,
        *,
        embedding_provider: EmbeddingProvider,
        cache: SemanticCache,
        llm_resolver: Callable[[ModelConfig], LLMProvider] = resolve_llm_provider,
    ) -> None:
        self._session = session
        self._repo = DocumentRepository(session)
        self._embeddings = embedding_provider
        self._cache = cache
        self._resolve = llm_resolver

    def stream(
        self,
        *,
        kb_id: uuid.UUID,
        query: str,
        history: list[ChatMessage] | None = None,
        options: PipelineOptions | None = None,
        user_id: uuid.UUID | None = None,
        source: str = "chat",
    ) -> Iterator[dict]:
        opts = options or PipelineOptions.from_settings()
        history = history or []
        request_id = uuid.uuid4().hex
        t0 = time.perf_counter()
        trace: list[dict] = []
        nodes: dict[str, str] = {n: "idle" for n in _ALL_NODES}

        models = get_enabled_models(self._session)
        if not models:
            raise ValueError("No enabled models configured.")
        top_model = most_capable(models)
        budget_state = (
            compute_budget_state(self._session, user_id) if user_id else None
        )
        budget_at_risk = bool(budget_state and budget_state["at_risk"])

        seq = {"n": 0}
        t_last = {"t": t0}

        def ev(stage: str, event_type: str, status: str = "completed", **meta) -> dict:
            now = time.perf_counter()
            seq["n"] += 1
            e = {
                "request_id": request_id,
                "event_id": f"{request_id}-{seq['n']}",
                "seq": seq["n"],
                "stage": stage,
                "event_type": event_type,
                "status": status,
                "ts": _now(),
                "duration_ms": round((now - t_last["t"]) * 1000, 2),
                "elapsed_ms": round((now - t0) * 1000, 2),
                "metadata": meta,
            }
            t_last["t"] = now
            trace.append(e)
            return e

        yield ev("query", "QUERY_RECEIVED", chars=len(query))
        query_embedding = self._embeddings.embed_texts([query])[0]
        signature = self._repo.current_version_signature(kb_id)

        # ---- Semantic cache ----
        if opts.cache_enabled:
            yield ev("cache", "CACHE_CHECK_STARTED", status="processing")
            hit = self._cache.lookup(
                kb_id=kb_id, signature=signature,
                query_embedding=query_embedding,
                threshold=settings.cache_similarity_threshold,
            )
            if hit is not None:
                nodes["semantic_cache"] = "completed"
                for n in _ALL_NODES:
                    if n not in ("semantic_cache", "final_answer"):
                        nodes[n] = "skipped"
                nodes["final_answer"] = "completed"
                yield ev("cache", "CACHE_HIT", similarity=hit.similarity,
                         age_seconds=hit.age_seconds, hit_count=hit.hit_count)
                yield from self._emit_tokens(hit.answer)
                analysis = self._cache_analysis(request_id, hit, nodes, trace, t0, budget_state)
                self._record_telemetry(request_id, user_id, kb_id, source, None, analysis, {})
                yield ev("answer", "ANSWER_READY", cache_hit=True)
                yield {"event_type": "final", "answer": hit.answer, "analysis": analysis}
                return
            nodes["semantic_cache"] = "completed"
            yield ev("cache", "CACHE_MISS")
        else:
            nodes["semantic_cache"] = "skipped"

        # ---- Complexity ----
        yield ev("analyzer", "QUERY_ANALYSIS_STARTED", status="processing")
        complexity = analyze_complexity(
            query, min_depth=settings.min_retrieval_depth, max_depth=settings.max_retrieval_depth
        )
        nodes["query_analyzer"] = "completed"
        yield ev("analyzer", "QUERY_ANALYSIS_COMPLETED",
                 complexity=complexity.complexity_score,
                 reasoning_level=complexity.reasoning_level,
                 recommended_tier=complexity.recommended_model_tier)

        # ---- Retrieval ----
        if opts.retrieval_enabled:
            yield ev("retrieval", "RETRIEVAL_STARTED", status="processing")
            retrieval = HybridRetriever(self._session).retrieve(
                kb_id=kb_id, query=query, query_embedding=query_embedding,
                candidate_pool=settings.retrieval_candidates, rerank_top_k=settings.rerank_top_k,
            )
            for node in ("hybrid_retrieval", "vector_db", "bm25"):
                nodes[node] = "completed" if retrieval.stats["corpus_size"] else "skipped"
            yield ev("retrieval", "RETRIEVAL_COMPLETED", **retrieval.stats)
            nodes["reranker"] = "completed" if retrieval.candidates else "skipped"
            yield ev("reranker", "RERANKING_COMPLETED", confidence=round(retrieval.confidence, 4))
        else:
            retrieval = HybridRetriever(self._session).retrieve(
                kb_id=kb_id, query=query, query_embedding=query_embedding,
                candidate_pool=0, rerank_top_k=0,
            )
            for node in ("hybrid_retrieval", "vector_db", "bm25", "reranker"):
                nodes[node] = "skipped"

        # ---- Adaptive retrieval ----
        if opts.retrieval_enabled and opts.adaptive_enabled:
            adaptive = select_adaptive(
                retrieval.candidates, recommended_depth=complexity.recommended_retrieval_depth
            )
            nodes["adaptive_retrieval"] = "completed"
            yield ev("adaptive", "ADAPTIVE_RETRIEVAL_COMPLETED", **adaptive.stats)
            selected_chunks = adaptive.selected
            adaptive_stats = adaptive.stats
        else:
            selected_chunks = retrieval.candidates[: settings.rerank_top_k]
            nodes["adaptive_retrieval"] = "skipped"
            adaptive_stats = {"selected": len(selected_chunks), "adaptive": False}

        # ---- Compression (adaptively skipped on the fast path) ----
        # A simple, well-supported query whose selected context is already compact
        # gains almost nothing from compression while risking the loss of evidence
        # the grounding check depends on. Skip it and show that in the pipeline.
        fast_path = (
            opts.adaptive_pipeline
            and opts.compression_enabled
            and complexity.reasoning_level == "low"
            and retrieval.confidence >= settings.fast_path_confidence
            and 0 < len(selected_chunks) <= settings.fast_path_max_chunks
        )
        compress_now = opts.compression_enabled and not fast_path
        compression = compress_context(
            selected_chunks, query=query, enabled=compress_now
        )
        if compress_now:
            nodes["context_compressor"] = "completed"
            yield ev("compression", "COMPRESSION_COMPLETED",
                     tokens_before=compression.tokens_before,
                     tokens_after=compression.tokens_after, ratio=compression.ratio)
        else:
            nodes["context_compressor"] = "skipped"
            if fast_path:
                yield ev("compression", "COMPRESSION_SKIPPED",
                         reason="compact high-confidence context",
                         chunks=len(selected_chunks),
                         confidence=round(retrieval.confidence, 4))

        baseline_context_tokens = sum(
            estimate_tokens(c.chunk.content) for c in retrieval.candidates
        )

        # ---- Routing ----
        if opts.routing_enabled:
            yield ev("router", "ROUTING_STARTED", status="processing")
            routing = route(
                models=models, complexity=complexity,
                retrieval_confidence=retrieval.confidence,
                quality_threshold=settings.grounding_threshold,
                budget_at_risk=budget_at_risk,
                low_confidence_threshold=settings.router_low_confidence_threshold,
            )
            model = routing.model
            nodes["cost_quality_router"] = "completed"
            yield ev("router", "ROUTING_DECISION", selected_model=model.model_name,
                     tier=model.tier, provider=model.provider, is_local=model.is_local,
                     reasons=routing.reasons, alternatives=routing.alternatives)
        else:
            model = self._forced_model(opts, models, top_model)
            routing = RoutingDecision(model=model, required_rank=model.capability_rank,
                                      reasons=[f"forced: {model.model_name}"],
                                      alternatives=[])
            nodes["cost_quality_router"] = "skipped"

        # ---- Generation + grounding + escalation ----
        doc_names = self._document_names(retrieval.candidates)
        passages = [_Passage(text=p.text, source=p.source) for p in compression.passages]
        attempts = 0
        escalated = False
        escalation_path = [model.model_name]
        escalation_reason: str | None = None
        answer = ""
        usage_prompt = usage_completion = 0
        grounding = None

        while True:
            nodes[_TIER_NODE.get(model.tier, "small_llm")] = "completed"
            messages = self._build_messages(history, query, passages)
            provider = self._resolve(model)
            yield ev("llm", "LLM_REQUEST_STARTED", model=model.model_name,
                     provider=provider.name, is_local=model.is_local)

            parts: list[str] = []
            for sev in provider.stream(
                messages=messages, model=model.model_name,
                max_tokens=settings.llm_max_output_tokens, temperature=settings.llm_temperature,
            ):
                if isinstance(sev, StreamDelta):
                    parts.append(sev.text)
                    yield {"event_type": "token", "text": sev.text}
                elif isinstance(sev, StreamUsage):
                    usage_prompt = sev.usage.prompt_tokens
                    usage_completion = sev.usage.completion_tokens
            answer = "".join(parts).strip()
            yield ev("llm", "LLM_REQUEST_COMPLETED", completion_tokens=usage_completion)

            if opts.verification_enabled:
                yield ev("grounding", "GROUNDING_STARTED", status="processing")
                grounding = verify_grounding(
                    answer=answer, passages=[p.text for p in passages],
                    threshold=settings.grounding_threshold, num_sources=len(passages),
                )
                nodes["grounding_validator"] = "completed"
                yield ev("grounding", "GROUNDING_COMPLETED",
                         grounding_score=grounding.grounding_score, verdict=grounding.verdict)
            else:
                nodes["grounding_validator"] = "skipped"

            if (
                not opts.escalation_enabled
                or grounding is None
                or attempts >= settings.max_escalations
            ):
                break
            # Multi-signal decision: grounding alone does not force an expensive
            # retry. A borderline miss on a simple, well-supported answer is held
            # on the cheaper model; a genuine failure still escalates.
            decision = decide_escalation(
                grounding=grounding,
                complexity=complexity,
                retrieval_confidence=retrieval.confidence,
                threshold=settings.grounding_threshold,
                grounding_margin=settings.escalation_grounding_margin,
                min_confidence=settings.escalation_min_confidence,
            )
            if not decision.escalate:
                escalation_reason = decision.reason
                yield ev("escalation", "ESCALATION_SKIPPED", status="completed",
                         reason=decision.reason,
                         grounding_score=grounding.grounding_score)
                break
            nxt = next_tier_up(models, model)
            if nxt is None:
                break
            attempts += 1
            escalated = True
            escalation_reason = decision.reason
            nodes["escalation"] = "completed"
            yield ev("escalation", "ESCALATION_STARTED",
                     from_model=model.model_name, to_model=nxt.model_name,
                     reason=decision.reason)
            widened = compress_context(
                retrieval.candidates, query=query, enabled=opts.compression_enabled
            )
            # Escalation widens (and, if enabled, actually compresses) the context;
            # keep the node state consistent with what really executed.
            if widened.stats.get("enabled"):
                nodes["context_compressor"] = "completed"
            passages = [_Passage(text=p.text, source=p.source) for p in widened.passages]
            compression = widened
            model = nxt
            escalation_path.append(model.model_name)
            yield {"event_type": "reset"}
            yield ev("escalation", "ESCALATION_COMPLETED", new_model=model.model_name)

        if nodes["escalation"] == "idle":
            nodes["escalation"] = "skipped"
        nodes["final_answer"] = "completed"

        # ---- Cost + analysis ----
        # compress_context records in its stats whether it actually ran; this is
        # the single source of truth for the compression telemetry (it also tracks
        # the escalation re-compression, which reassigns `compression`).
        compression_executed = bool(compression.stats.get("enabled"))
        if compression_executed:
            compression_reason = None
        elif not opts.compression_enabled:
            compression_reason = "disabled"
        else:
            compression_reason = "compact high-confidence context"

        cost = compute_cost(
            selected=model, baseline=top_model,
            prompt_tokens=usage_prompt, completion_tokens=usage_completion,
            context_tokens_before=compression.tokens_before,
            context_tokens_after=compression.tokens_after,
            baseline_context_tokens=baseline_context_tokens,
        )
        citations = self._build_citations(passages, doc_names)
        latency_ms = round((time.perf_counter() - t0) * 1000)
        provider_name = self._resolve(model).name

        analysis = {
            "request_id": request_id,
            "cache": {"hit": False, "enabled": opts.cache_enabled},
            "complexity": {
                "score": complexity.complexity_score,
                "reasoning_level": complexity.reasoning_level,
                "ambiguity": complexity.ambiguity_score,
                "recommended_tier": complexity.recommended_model_tier,
                "reasons": complexity.reasons,
            },
            "retrieval": {
                **retrieval.stats,
                "confidence": round(retrieval.confidence, 4),
                # The chunks actually sent to the model (post adaptive selection),
                # distinct from the reranked candidate count.
                "selected": adaptive_stats.get("selected", len(selected_chunks)),
            },
            "adaptive": adaptive_stats,
            "compression": {
                # Reflect whether compression ACTUALLY executed on the final
                # context (compress_context records this in its stats), so this
                # agrees with node_states.context_compressor and the cost breakdown.
                "enabled": compression_executed,
                "executed": compression_executed,
                "skipped": not compression_executed,
                "reason": compression_reason,
                "tokens_before": compression.tokens_before,
                "tokens_after": compression.tokens_after,
                "ratio": compression.ratio,
            },
            "routing": {
                "selected_model": model.model_name, "tier": model.tier,
                "provider": model.provider, "is_local": model.is_local,
                "reasons": routing.reasons, "alternatives": routing.alternatives,
            },
            "llm": {
                "provider": provider_name, "model": model.model_name,
                "is_local": model.is_local,
                "prompt_tokens": usage_prompt, "completion_tokens": usage_completion,
                "total_tokens": usage_prompt + usage_completion,
            },
            "grounding": {
                "score": grounding.grounding_score if grounding else None,
                "verdict": grounding.verdict if grounding else None,
                "citation_coverage": grounding.citation_coverage if grounding else None,
                "evidence_coverage": grounding.evidence_coverage if grounding else None,
                "is_refusal": grounding.is_refusal if grounding else False,
            },
            "cost": {
                "actual_usd": cost.actual_usd, "baseline_usd": cost.baseline_usd,
                "saved_usd": cost.saved_usd, "saved_pct": cost.saved_pct,
                "breakdown": cost.breakdown,
            },
            "escalation": {
                "occurred": escalated, "attempts": attempts, "path": escalation_path,
                "reason": escalation_reason,
            },
            "budget": budget_state,
            "latency_ms": latency_ms,
            "node_states": nodes,
            "trace": trace,
            "citations": citations,
        }

        if opts.cache_enabled and grounding and grounding.verdict:
            self._cache.store(
                kb_id=kb_id, signature=signature, query=query,
                query_embedding=query_embedding, answer=answer,
                metadata={
                    "model": model.model_name, "provider": provider_name,
                    "is_local": model.is_local,
                    "prompt_tokens": usage_prompt, "completion_tokens": usage_completion,
                    "cost_usd": cost.actual_usd, "baseline_cost_usd": cost.baseline_usd,
                    "grounding_score": grounding.grounding_score, "citations": citations,
                },
            )

        # Query features + outcome summary — feeds analytics and future learned routing.
        query_features = {
            "complexity": complexity.complexity_score,
            "reasoning_level": complexity.reasoning_level,
            "ambiguity": complexity.ambiguity_score,
            "retrieval_confidence": round(retrieval.confidence, 4),
            "corpus_size": retrieval.stats.get("corpus_size", 0),
            "reranked": retrieval.stats.get("reranked", 0),
            "selected_chunks": adaptive_stats.get("selected", 0),
            "tokens_before": compression.tokens_before,
            "tokens_after": compression.tokens_after,
            "citation_coverage": grounding.citation_coverage if grounding else None,
        }
        self._record_telemetry(request_id, user_id, kb_id, source, model, analysis, query_features)

        yield ev("answer", "ANSWER_READY", latency_ms=latency_ms)
        yield {"event_type": "final", "answer": answer, "analysis": analysis}

    # ------------------------------------------------------------------ #
    def _forced_model(
        self, opts: PipelineOptions, models: list[ModelConfig], fallback: ModelConfig
    ) -> ModelConfig:
        if opts.forced_model:
            found = get_model_by_name(self._session, opts.forced_model)
            if found and found.enabled:
                return found
        return fallback

    def _record_telemetry(
        self, request_id, user_id, kb_id, source, model, analysis, query_features
    ) -> None:
        llm = analysis.get("llm", {})
        cost = analysis.get("cost", {})
        grounding = analysis.get("grounding", {})
        row = QueryTelemetry(
            request_id=request_id, user_id=user_id, knowledge_base_id=kb_id, source=source,
            query_features=query_features or None,
            model=llm.get("model"), provider=llm.get("provider"),
            is_local=bool(llm.get("is_local")),
            prompt_tokens=llm.get("prompt_tokens", 0) or 0,
            completion_tokens=llm.get("completion_tokens", 0) or 0,
            total_tokens=llm.get("total_tokens", 0) or 0,
            cost_usd=cost.get("actual_usd", 0.0) or 0.0,
            baseline_cost_usd=cost.get("baseline_usd", 0.0) or 0.0,
            latency_ms=analysis.get("latency_ms", 0) or 0,
            grounding_score=grounding.get("score"),
            cache_hit=bool(analysis.get("cache", {}).get("hit")),
            escalated=bool(analysis.get("escalation", {}).get("occurred")),
            routing_reason="; ".join(analysis.get("routing", {}).get("reasons", [])) or None,
            savings_breakdown=cost.get("breakdown"),
        )
        self._session.add(row)
        self._session.flush()

    def _emit_tokens(self, text: str) -> Iterator[dict]:
        for i, word in enumerate(text.split(" ")):
            yield {"event_type": "token", "text": word if i == 0 else " " + word}

    def _build_messages(
        self, history: list[ChatMessage], query: str, passages: list[_Passage]
    ) -> list[ChatMessage]:
        block = "\n".join(f"[{i}] {p.text}" for i, p in enumerate(passages, 1))
        user = ChatMessage("user", f"Context:\n{block}\n\nQuestion: {query}")
        return [ChatMessage("system", _SYSTEM_PROMPT), *history, user]

    def _document_names(self, candidates: list[ScoredChunk]) -> dict[uuid.UUID, str]:
        doc_ids = {c.chunk.document_id for c in candidates}
        if not doc_ids:
            return {}
        from sqlalchemy import select

        rows = self._session.execute(
            select(Document.id, Document.filename).where(Document.id.in_(doc_ids))
        ).all()
        return {row.id: row.filename for row in rows}

    def _build_citations(
        self, passages: list[_Passage], doc_names: dict[uuid.UUID, str]
    ) -> list[dict]:
        out = []
        for i, p in enumerate(passages, 1):
            c = p.source.chunk
            out.append({
                "index": i, "chunk_id": str(c.id), "document_id": str(c.document_id),
                "filename": doc_names.get(c.document_id, "document"),
                "page_number": c.page_number, "chunk_index": c.chunk_index,
                "snippet": c.content[:240], "score": round(p.source.score, 4),
            })
        return out

    def _cache_analysis(self, request_id, hit, nodes, trace, t0, budget_state) -> dict:
        latency_ms = round((time.perf_counter() - t0) * 1000)
        meta = hit.metadata
        baseline = meta.get("baseline_cost_usd", 0.0)
        cost = cache_hit_cost(baseline)
        return {
            "request_id": request_id,
            "cache": {"hit": True, "enabled": True, "similarity": hit.similarity,
                      "cached_query": hit.cached_query, "age_seconds": hit.age_seconds,
                      "hit_count": hit.hit_count},
            "llm": {"provider": meta.get("provider"), "model": meta.get("model"),
                    "is_local": meta.get("is_local", False),
                    "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
            "grounding": {"score": meta.get("grounding_score"), "verdict": True},
            "cost": {"actual_usd": cost.actual_usd, "baseline_usd": cost.baseline_usd,
                     "saved_usd": cost.saved_usd, "saved_pct": cost.saved_pct,
                     "breakdown": cost.breakdown},
            "escalation": {"occurred": False, "attempts": 0, "path": []},
            "budget": budget_state,
            "latency_ms": latency_ms,
            "node_states": nodes, "trace": trace,
            "citations": meta.get("citations", []),
        }
