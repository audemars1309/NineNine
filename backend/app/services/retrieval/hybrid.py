"""Hybrid retriever orchestrating vector + BM25 -> RRF fusion -> rerank."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.models.document_chunk import DocumentChunk
from app.repositories.document_repository import DocumentRepository
from app.services.retrieval.bm25 import bm25_search
from app.services.retrieval.fusion import reciprocal_rank_fusion
from app.services.retrieval.reranker import rerank
from app.services.retrieval.vector import vector_search

# How many head items of each method's ranking to compare for agreement.
_AGREEMENT_WINDOW = 10
# Corroboration bonuses added on top of the best-evidence score (see
# _compute_confidence). Each is capped so confidence stays anchored to real
# relevance and can rise at most +0.20 above the top score.
_BONUS_AGREEMENT = 0.10  # vector and BM25 independently surface the same chunks
_BONUS_BREADTH = 0.05  # several strong chunks, not one lucky hit
_BONUS_SEPARATION = 0.05  # the top evidence clearly stands out from the rest


@dataclass
class ScoredChunk:
    chunk: DocumentChunk
    score: float  # rerank score in [0,1]


@dataclass
class RetrievalResult:
    candidates: list[ScoredChunk]
    confidence: float  # calibrated retrieval confidence in [0,1]
    stats: dict = field(default_factory=dict)


def _method_agreement(
    vec_hits: list[tuple[uuid.UUID, float]],
    bm25_hits: list[tuple[uuid.UUID, float]],
    window: int = _AGREEMENT_WINDOW,
) -> float:
    """Jaccard overlap of the two retrievers' head rankings.

    When vector search and lexical BM25 independently surface the same chunks, the
    evidence is corroborated and confidence should be higher; when they disagree,
    the retrieval is shakier. Returns 0..1 (0 when either side is empty).
    """
    vec_ids = {i for i, _ in vec_hits[:window]}
    bm25_ids = {i for i, _ in bm25_hits[:window]}
    if not vec_ids or not bm25_ids:
        return 0.0
    return len(vec_ids & bm25_ids) / len(vec_ids | bm25_ids)


def _compute_confidence(
    candidates: list[ScoredChunk],
    agreement: float,
) -> tuple[float, dict]:
    """Calibrated retrieval confidence, anchored to the best-evidence score.

    A single top-1 rerank score is a thin proxy: a factual answer can sit in a
    chunk whose query overlap is modest (function-word-heavy questions), while a
    single lucky lexical hit can look confident on otherwise weak retrieval.

    Confidence therefore starts from the *quality of the best evidence* (the top
    rerank score — the same quantity the pipeline used before) and is refined
    UPWARD by corroboration signals: whether the two retrieval methods *agree*,
    whether *several* strong chunks support the answer (breadth), and whether the
    top evidence clearly *separates* from the rest. Keeping the top score as the
    anchor means confidence stays on the same scale as before (so thresholds
    remain meaningful) and never claims more than the evidence supports — the
    extra terms only reward independent corroboration, capped at +0.20.
    """
    if not candidates:
        return 0.0, {}
    top = candidates[0].score
    head = [c.score for c in candidates[:5]]
    mean_head = sum(head) / len(head)
    rest = [c.score for c in candidates[1:6]]
    separation = max(0.0, top - (sum(rest) / len(rest))) if rest else 0.0

    breadth = (mean_head / top) if top > 0 else 0.0  # 0..1: how strong the head is
    confidence = (
        top
        + _BONUS_AGREEMENT * agreement
        + _BONUS_BREADTH * min(1.0, breadth)
        + _BONUS_SEPARATION * min(1.0, separation)
    )
    confidence = max(0.0, min(1.0, confidence))
    signals = {
        "top_score": round(top, 4),
        "mean_head_score": round(mean_head, 4),
        "method_agreement": round(agreement, 4),
        "separation": round(separation, 4),
    }
    return round(confidence, 4), signals


class HybridRetriever:
    def __init__(self, session: Session) -> None:
        self._session = session
        self._repo = DocumentRepository(session)

    def retrieve(
        self,
        *,
        kb_id: uuid.UUID,
        query: str,
        query_embedding: list[float],
        candidate_pool: int,
        rerank_top_k: int,
    ) -> RetrievalResult:
        corpus = self._repo.list_current_chunks_for_kb(kb_id)
        chunk_map = {c.id: c for c in corpus}

        vec_hits = vector_search(
            self._session,
            kb_id=kb_id,
            query_embedding=query_embedding,
            corpus=corpus,
            top_k=candidate_pool,
        )
        bm25_hits = bm25_search(query, corpus, candidate_pool)

        fused = reciprocal_rank_fusion(vec_hits, bm25_hits)
        fused_chunks = [chunk_map[i] for i, _ in fused[:candidate_pool] if i in chunk_map]

        reranked = rerank(
            query=query, query_embedding=query_embedding, candidates=fused_chunks
        )
        top = reranked[:rerank_top_k]
        candidates = [ScoredChunk(chunk=chunk_map[i], score=s) for i, s in top]

        agreement = _method_agreement(vec_hits, bm25_hits)
        confidence, confidence_signals = _compute_confidence(candidates, agreement)
        stats = {
            "corpus_size": len(corpus),
            "vector_candidates": len(vec_hits),
            "bm25_candidates": len(bm25_hits),
            "fused_candidates": len(fused),
            "reranked": len(candidates),
            "confidence_signals": confidence_signals,
        }
        return RetrievalResult(candidates=candidates, confidence=confidence, stats=stats)
