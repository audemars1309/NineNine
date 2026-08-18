"""Query complexity analysis.

An explainable, deterministic estimator (not length alone): it combines query
length, reasoning/multi-hop cues, comparison/enumeration cues, and ambiguity
signals into a complexity score, and derives a recommended retrieval depth and
model tier. The interface is designed so a learned classifier can replace the
scoring later without changing callers.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_WORD_RE = re.compile(r"[a-z0-9]+")
_REASONING_CUES = {
    "why", "how", "explain", "cause", "because", "impact", "reason", "effect",
    "consequence", "relationship", "derive", "justify",
}
_COMPARISON_CUES = {"compare", "versus", "vs", "difference", "differ", "better", "worse"}
_ENUMERATION_CUES = {"list", "all", "every", "each", "enumerate", "steps"}
_AMBIGUITY_CUES = {"it", "this", "that", "they", "those", "these", "thing"}


@dataclass
class ComplexityResult:
    complexity_score: float  # 0..1
    reasoning_level: str  # "low" | "medium" | "high"
    ambiguity_score: float  # 0..1
    recommended_retrieval_depth: int
    recommended_model_tier: str  # "small" | "medium" | "large"
    reasons: list[str] = field(default_factory=list)


def analyze_complexity(
    query: str, *, min_depth: int, max_depth: int
) -> ComplexityResult:
    tokens = _WORD_RE.findall(query.lower())
    token_set = set(tokens)
    n = len(tokens)
    reasons: list[str] = []

    # Length signal (saturating).
    length_signal = min(1.0, n / 30.0)
    if n >= 20:
        reasons.append(f"long query ({n} words)")

    reasoning_hits = len(token_set & _REASONING_CUES)
    comparison_hits = len(token_set & _COMPARISON_CUES)
    enumeration_hits = len(token_set & _ENUMERATION_CUES)
    conjunctions = tokens.count("and") + tokens.count("or")
    question_marks = query.count("?")

    if reasoning_hits:
        reasons.append("reasoning cue present")
    if comparison_hits:
        reasons.append("comparison requested")
    if enumeration_hits:
        reasons.append("enumeration requested")
    if question_marks > 1:
        reasons.append("multiple questions")

    complexity = (
        0.30 * length_signal
        + 0.25 * min(1.0, reasoning_hits / 2)
        + 0.15 * min(1.0, comparison_hits)
        + 0.15 * min(1.0, conjunctions / 2)
        + 0.15 * min(1.0, max(0, question_marks - 1))
    )
    complexity = round(min(1.0, complexity), 3)

    # Ambiguity: vague pronouns and very short queries raise it.
    ambiguity = 0.0
    if n <= 3:
        ambiguity += 0.5
        reasons.append("very short / underspecified query")
    ambiguity += 0.15 * len(token_set & _AMBIGUITY_CUES)
    ambiguity = round(min(1.0, ambiguity), 3)

    if complexity < 0.4:
        reasoning_level, tier = "low", "small"
    elif complexity < 0.7:
        reasoning_level, tier = "medium", "medium"
    else:
        reasoning_level, tier = "high", "large"

    depth = min_depth + round(complexity * (max_depth - min_depth))
    # Enumeration/list questions ("list all my projects") need breadth to cover
    # every item, but not deeper reasoning — so they widen retrieval by one chunk
    # WITHOUT raising the model tier or the complexity score. This keeps "list"
    # queries on the cheap tier while still retrieving enough evidence.
    if enumeration_hits:
        depth += 1
    depth = max(min_depth, min(max_depth, depth))

    return ComplexityResult(
        complexity_score=complexity,
        reasoning_level=reasoning_level,
        ambiguity_score=ambiguity,
        recommended_retrieval_depth=depth,
        recommended_model_tier=tier,
        reasons=reasons or ["baseline"],
    )
