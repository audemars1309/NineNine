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


@dataclass
class ScoredChunk:
    chunk: DocumentChunk
    score: float  # rerank score in [0,1]


@dataclass
class RetrievalResult:
    candidates: list[ScoredChunk]
    confidence: float  # top rerank score
    stats: dict = field(default_factory=dict)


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

        confidence = candidates[0].score if candidates else 0.0
        stats = {
            "corpus_size": len(corpus),
            "vector_candidates": len(vec_hits),
            "bm25_candidates": len(bm25_hits),
            "fused_candidates": len(fused),
            "reranked": len(candidates),
        }
        return RetrievalResult(candidates=candidates, confidence=confidence, stats=stats)
