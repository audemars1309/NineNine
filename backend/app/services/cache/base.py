"""Semantic cache protocol and shared types/helpers."""

from __future__ import annotations

import math
import uuid
from dataclasses import dataclass
from typing import Protocol


@dataclass
class CacheHit:
    answer: str
    similarity: float
    cached_query: str
    age_seconds: float
    hit_count: int
    metadata: dict  # original analysis subset (model, tokens, cost, citations, grounding)


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


class SemanticCache(Protocol):
    """Stores prior answers keyed by query embedding, scoped and version-tagged.

    A lookup returns a hit only when a sufficiently similar prior query exists AND
    its stored knowledge-base signature still matches the current one, so stale
    entries never serve wrong answers.
    """

    def lookup(
        self,
        *,
        kb_id: uuid.UUID,
        signature: str,
        query_embedding: list[float],
        threshold: float,
    ) -> CacheHit | None: ...

    def store(
        self,
        *,
        kb_id: uuid.UUID,
        signature: str,
        query: str,
        query_embedding: list[float],
        answer: str,
        metadata: dict,
    ) -> None: ...

    def invalidate(self, kb_id: uuid.UUID) -> None: ...
