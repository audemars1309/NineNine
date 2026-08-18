"""Lightweight reranker.

A neural cross-encoder would pull in torch (~GB) and heavy latency. Instead this
computes an explainable relevance score per candidate by combining semantic
similarity (query-embedding vs chunk-embedding cosine) with lexical overlap
(query terms present in the chunk). This is the "or equivalent" the spec allows;
the interface is stable so a neural reranker can replace it later.
"""

from __future__ import annotations

import math
import re
import uuid

from app.models.document_chunk import DocumentChunk

_WORD_RE = re.compile(r"[a-z0-9]+")
_SEMANTIC_WEIGHT = 0.7
_LEXICAL_WEIGHT = 0.3


def _tokens(text: str) -> set[str]:
    return set(_WORD_RE.findall(text.lower()))


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


def rerank(
    *,
    query: str,
    query_embedding: list[float],
    candidates: list[DocumentChunk],
) -> list[tuple[uuid.UUID, float]]:
    """Return candidates as (chunk_id, rerank_score in [0,1]), best first."""
    query_terms = _tokens(query)
    scored: list[tuple[uuid.UUID, float]] = []
    for chunk in candidates:
        semantic = max(0.0, _cosine(query_embedding, list(chunk.embedding)))
        chunk_terms = _tokens(chunk.content)
        lexical = (
            len(query_terms & chunk_terms) / len(query_terms) if query_terms else 0.0
        )
        # Cast to a plain Python float: on Postgres, pgvector returns embeddings
        # as numpy arrays, so the cosine yields numpy.float64 — which is not
        # JSON-serializable and would break the SSE/WS event stream downstream.
        score = float(_SEMANTIC_WEIGHT * semantic + _LEXICAL_WEIGHT * lexical)
        scored.append((chunk.id, score))
    scored.sort(key=lambda t: t[1], reverse=True)
    return scored
