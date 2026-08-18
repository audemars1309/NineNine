"""Adaptive retrieval depth.

Rather than a fixed Top-K, the number of chunks kept adapts to the recommended
depth (from complexity) and to the actual relevance profile: trailing candidates
whose score falls well below the top are dropped, and retrieval stops once
sufficient evidence is present. Explainable and deterministic.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.services.retrieval.hybrid import ScoredChunk

_RELATIVE_KEEP_THRESHOLD = 0.4  # keep chunks scoring >= 40% of the top score


@dataclass
class AdaptiveResult:
    selected: list[ScoredChunk]
    confidence: float
    stats: dict = field(default_factory=dict)


def select_adaptive(
    candidates: list[ScoredChunk], *, recommended_depth: int
) -> AdaptiveResult:
    if not candidates:
        return AdaptiveResult(selected=[], confidence=0.0, stats={"initial": 0, "selected": 0})

    top_score = candidates[0].score
    threshold = top_score * _RELATIVE_KEEP_THRESHOLD

    selected: list[ScoredChunk] = []
    for i, cand in enumerate(candidates[:recommended_depth]):
        if i == 0 or cand.score >= threshold:
            selected.append(cand)
        else:
            break  # scores have dropped off; stop retrieving

    second = candidates[1].score if len(candidates) > 1 else 0.0
    stats = {
        "initial_candidates": len(candidates),
        "recommended_depth": recommended_depth,
        "selected": len(selected),
        "top_score": round(top_score, 4),
        "score_gap": round(top_score - second, 4),
    }
    return AdaptiveResult(selected=selected, confidence=top_score, stats=stats)
