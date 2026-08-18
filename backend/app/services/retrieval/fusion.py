"""Reciprocal Rank Fusion (RRF).

Combines multiple ranked lists into one without needing comparable raw scores —
each list contributes 1/(k + rank) per item. Robust and explainable.
"""

from __future__ import annotations

import uuid

_RRF_K = 60


def reciprocal_rank_fusion(
    *ranked_lists: list[tuple[uuid.UUID, float]], k: int = _RRF_K
) -> list[tuple[uuid.UUID, float]]:
    """Fuse ranked (id, score) lists into one ranked (id, rrf_score) list."""
    fused: dict[uuid.UUID, float] = {}
    for ranked in ranked_lists:
        for rank, (item_id, _score) in enumerate(ranked):
            fused[item_id] = fused.get(item_id, 0.0) + 1.0 / (k + rank + 1)
    return sorted(fused.items(), key=lambda t: t[1], reverse=True)
