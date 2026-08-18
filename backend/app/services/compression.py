"""Context compression.

Extractive, query-aware sentence selection: within each retrieved chunk, keep the
sentences most relevant to the query and drop the rest, cutting prompt tokens
while preserving answer-critical content (every chunk keeps at least its single
most relevant sentence). Deterministic and explainable; token counts are real
character-based estimates before vs after.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.services.llm.base import estimate_tokens
from app.services.retrieval.hybrid import ScoredChunk

_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")
_WORD_RE = re.compile(r"[a-z0-9]+")
# Keep sentences until this fraction of a chunk's sentences is retained (min 1).
_MAX_KEEP_FRACTION = 0.6


def _tokens(text: str) -> set[str]:
    return set(_WORD_RE.findall(text.lower()))


@dataclass
class CompressedPassage:
    source: ScoredChunk
    text: str


@dataclass
class CompressionResult:
    passages: list[CompressedPassage]
    tokens_before: int
    tokens_after: int
    stats: dict = field(default_factory=dict)

    @property
    def ratio(self) -> float:
        return round(self.tokens_after / self.tokens_before, 3) if self.tokens_before else 1.0


def compress_context(
    selected: list[ScoredChunk], *, query: str, enabled: bool
) -> CompressionResult:
    tokens_before = sum(estimate_tokens(c.chunk.content) for c in selected)

    if not enabled:
        passages = [CompressedPassage(source=c, text=c.chunk.content) for c in selected]
        return CompressionResult(
            passages=passages,
            tokens_before=tokens_before,
            tokens_after=tokens_before,
            stats={"enabled": False},
        )

    query_terms = _tokens(query)
    passages = []
    for cand in selected:
        sentences = [s.strip() for s in _SENTENCE_RE.split(cand.chunk.content) if s.strip()]
        if not sentences:
            passages.append(CompressedPassage(source=cand, text=cand.chunk.content))
            continue
        scored = sorted(
            sentences,
            key=lambda s: len(query_terms & _tokens(s)),
            reverse=True,
        )
        keep_n = max(1, round(len(sentences) * _MAX_KEEP_FRACTION))
        kept = [s for s in scored if len(query_terms & _tokens(s)) > 0][:keep_n]
        if not kept:
            kept = [scored[0]]  # always preserve the most relevant sentence
        # Restore original order for readability.
        kept_set = set(kept)
        ordered = [s for s in sentences if s in kept_set]
        passages.append(CompressedPassage(source=cand, text=" ".join(ordered)))

    tokens_after = sum(estimate_tokens(p.text) for p in passages)
    return CompressionResult(
        passages=passages,
        tokens_before=tokens_before,
        tokens_after=tokens_after,
        stats={"enabled": True, "chunks": len(selected)},
    )
