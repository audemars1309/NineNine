"""Vector similarity search over document chunks.

On PostgreSQL this uses the pgvector cosine operator (`<=>`) and the HNSW index —
real approximate-nearest-neighbour search. On other dialects (SQLite tests) it
computes cosine similarity in Python over the provided chunk list. Both return
(chunk_id, similarity) pairs ranked best-first.
"""

from __future__ import annotations

import math
import uuid

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models.document_chunk import DocumentChunk


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


def vector_search(
    session: Session,
    *,
    kb_id: uuid.UUID,
    query_embedding: list[float],
    corpus: list[DocumentChunk],
    top_k: int,
) -> list[tuple[uuid.UUID, float]]:
    """Return the top_k (chunk_id, similarity) for the query embedding."""
    if not corpus:
        return []

    dialect = session.get_bind().dialect.name
    if dialect == "postgresql":
        return _pg_vector_search(
            session, kb_id=kb_id, query_embedding=query_embedding, top_k=top_k
        )
    # Generic fallback: cosine in Python over the in-memory corpus.
    scored = [
        (chunk.id, _cosine(query_embedding, list(chunk.embedding))) for chunk in corpus
    ]
    scored.sort(key=lambda t: t[1], reverse=True)
    return scored[:top_k]


def _pg_vector_search(
    session: Session,
    *,
    kb_id: uuid.UUID,
    query_embedding: list[float],
    top_k: int,
) -> list[tuple[uuid.UUID, float]]:
    literal = "[" + ",".join(repr(float(x)) for x in query_embedding) + "]"
    sql = text(
        """
        SELECT dc.id AS id, 1 - (dc.embedding <=> CAST(:qvec AS vector)) AS similarity
        FROM document_chunks dc
        JOIN document_versions dv ON dv.id = dc.document_version_id
        WHERE dc.knowledge_base_id = :kb
          AND dv.is_current = true
          AND dv.status = 'completed'
        ORDER BY dc.embedding <=> CAST(:qvec AS vector)
        LIMIT :k
        """
    )
    rows = session.execute(sql, {"qvec": literal, "kb": str(kb_id), "k": top_k}).all()
    return [(row.id, float(row.similarity)) for row in rows]
