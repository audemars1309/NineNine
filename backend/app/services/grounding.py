"""Grounding verification.

Checks whether an answer is supported by the retrieved context. Deterministic and
explainable: each answer sentence is matched against the context passages by
content-word overlap; the grounding score is the fraction of sentences supported.
Citation markers ([n]) are validated against the available passages. A transparent
refusal ("not enough information ...") is treated as grounded — there are no
unsupported factual claims to escalate on.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")
_WORD_RE = re.compile(r"[a-z0-9]+")
_CITATION_RE = re.compile(r"\[(\d+)\]")
_SUPPORT_THRESHOLD = 0.5  # fraction of a sentence's terms that must appear in context
_REFUSAL_MARKERS = ("could not find", "not enough information", "cannot find", "no information")


def _tokens(text: str) -> set[str]:
    return set(_WORD_RE.findall(text.lower()))


@dataclass
class GroundingResult:
    grounding_score: float  # 0..1
    verdict: bool  # passes the configured threshold
    supported_sentences: int
    total_sentences: int
    citation_coverage: float  # fraction of cited indices that are valid
    unsupported: list[str] = field(default_factory=list)
    is_refusal: bool = False


def verify_grounding(
    *, answer: str, passages: list[str], threshold: float, num_sources: int
) -> GroundingResult:
    lowered = answer.lower()
    if any(marker in lowered for marker in _REFUSAL_MARKERS):
        return GroundingResult(
            grounding_score=1.0,
            verdict=True,
            supported_sentences=0,
            total_sentences=0,
            citation_coverage=1.0,
            is_refusal=True,
        )

    # Strip citation markers before splitting into claim sentences.
    clean = _CITATION_RE.sub("", answer)
    sentences = [s.strip() for s in _SENTENCE_RE.split(clean) if s.strip()]
    passage_terms = [_tokens(p) for p in passages]

    supported = 0
    unsupported: list[str] = []
    for sentence in sentences:
        s_terms = _tokens(sentence)
        if not s_terms:
            continue
        best = max(
            (len(s_terms & pt) / len(s_terms) for pt in passage_terms),
            default=0.0,
        )
        if best >= _SUPPORT_THRESHOLD:
            supported += 1
        else:
            unsupported.append(sentence)

    total = len([s for s in sentences if _tokens(s)])
    score = round(supported / total, 3) if total else 1.0

    # Citation validity: every [n] must reference an existing source.
    cited = [int(n) for n in _CITATION_RE.findall(answer)]
    valid_cited = [n for n in cited if 1 <= n <= num_sources]
    citation_coverage = round(len(valid_cited) / len(cited), 3) if cited else 0.0

    return GroundingResult(
        grounding_score=score,
        verdict=score >= threshold,
        supported_sentences=supported,
        total_sentences=total,
        citation_coverage=citation_coverage,
        unsupported=unsupported[:5],
    )
