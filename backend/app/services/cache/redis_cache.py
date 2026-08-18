"""Redis-backed semantic cache.

Entries for a knowledge base live under one Redis list; lookup scans them and
scores by cosine similarity, filtering to the current KB signature. Suitable for
the demo scale; a RediSearch vector index can replace the scan later behind the
same interface.
"""

from __future__ import annotations

import json
import time
import uuid

import redis

from app.services.cache.base import CacheHit, cosine


def _key(kb_id: uuid.UUID) -> str:
    return f"nn:cache:{kb_id}"


class RedisSemanticCache:
    def __init__(self, client: redis.Redis) -> None:
        self._r = client

    def lookup(
        self,
        *,
        kb_id: uuid.UUID,
        signature: str,
        query_embedding: list[float],
        threshold: float,
    ) -> CacheHit | None:
        raw_entries = list(self._r.lrange(_key(kb_id), 0, -1))  # type: ignore[arg-type]
        best: dict | None = None
        best_idx = -1
        best_sim = -1.0
        for idx, raw in enumerate(raw_entries):
            entry = json.loads(raw)
            if entry["signature"] != signature:
                continue
            sim = cosine(query_embedding, entry["embedding"])
            if sim > best_sim:
                best_sim, best, best_idx = sim, entry, idx
        if best is None or best_sim < threshold:
            return None

        best["hit_count"] += 1
        self._r.lset(_key(kb_id), best_idx, json.dumps(best))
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
        entry = {
            "signature": signature,
            "query": query,
            "embedding": query_embedding,
            "answer": answer,
            "metadata": metadata,
            "created_at": time.time(),
            "hit_count": 0,
        }
        self._r.rpush(_key(kb_id), json.dumps(entry))

    def invalidate(self, kb_id: uuid.UUID) -> None:
        self._r.delete(_key(kb_id))
