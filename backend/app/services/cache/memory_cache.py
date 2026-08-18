"""In-process semantic cache (fallback when Redis is unavailable; used in tests)."""

from __future__ import annotations

import time
import uuid

from app.services.cache.base import CacheHit, cosine


class InMemorySemanticCache:
    def __init__(self) -> None:
        # kb_id -> list of entries
        self._store: dict[uuid.UUID, list[dict]] = {}

    def lookup(
        self,
        *,
        kb_id: uuid.UUID,
        signature: str,
        query_embedding: list[float],
        threshold: float,
    ) -> CacheHit | None:
        entries = self._store.get(kb_id, [])
        best: dict | None = None
        best_sim = -1.0
        for entry in entries:
            if entry["signature"] != signature:
                continue
            sim = cosine(query_embedding, entry["embedding"])
            if sim > best_sim:
                best_sim, best = sim, entry
        if best is None or best_sim < threshold:
            return None
        best["hit_count"] += 1
        return CacheHit(
            answer=best["answer"],
            similarity=round(best_sim, 4),
            cached_query=best["query"],
            age_seconds=round(time.time() - best["created_at"], 1),
            hit_count=best["hit_count"],
            metadata=best["metadata"],
        )

    def store(
        self,
        *,
        kb_id: uuid.UUID,
        signature: str,
        query: str,
        query_embedding: list[float],
        answer: str,
        metadata: dict,
    ) -> None:
        self._store.setdefault(kb_id, []).append(
            {
                "signature": signature,
                "query": query,
                "embedding": query_embedding,
                "answer": answer,
                "metadata": metadata,
                "created_at": time.time(),
                "hit_count": 0,
            }
        )

    def invalidate(self, kb_id: uuid.UUID) -> None:
        self._store.pop(kb_id, None)

    def clear(self) -> None:
        self._store.clear()
