"""Unit tests for the multi-signal escalation decision.

Escalation must not fire on a single low grounding signal when the query is simple
and well supported, yet must still fire when the cheaper model is genuinely
unreliable.
"""

from __future__ import annotations

from app.services.analysis.complexity import ComplexityResult
from app.services.escalation import decide_escalation
from app.services.grounding import GroundingResult

_THRESHOLD = 0.6
_MARGIN = 0.15
_MIN_CONF = 0.45


def _complexity(tier: str) -> ComplexityResult:
    return ComplexityResult(
        complexity_score=0.2 if tier == "small" else 0.8,
        reasoning_level="low" if tier == "small" else "high",
        ambiguity_score=0.0,
        recommended_retrieval_depth=3,
        recommended_model_tier=tier,
    )


def _grounding(score: float, *, verdict: bool, supported: int = 1, refusal: bool = False) -> GroundingResult:
    return GroundingResult(
        grounding_score=score,
        verdict=verdict,
        supported_sentences=supported,
        total_sentences=2,
        citation_coverage=1.0,
        evidence_coverage=1.0,
        is_refusal=refusal,
    )


def _decide(grounding: GroundingResult, complexity: ComplexityResult, confidence: float):
    return decide_escalation(
        grounding=grounding,
        complexity=complexity,
        retrieval_confidence=confidence,
        threshold=_THRESHOLD,
        grounding_margin=_MARGIN,
        min_confidence=_MIN_CONF,
    )


def test_passing_grounding_does_not_escalate() -> None:
    d = _decide(_grounding(0.8, verdict=True), _complexity("small"), 0.7)
    assert d.escalate is False


def test_borderline_miss_on_simple_well_supported_query_holds() -> None:
    # Grounding just below threshold, simple query, strong evidence, valid
    # citations → the cheaper model is trusted (no expensive escalation).
    d = _decide(_grounding(0.5, verdict=False), _complexity("small"), 0.6)
    assert d.escalate is False
    assert "hold" in d.reason


def test_clear_grounding_failure_escalates() -> None:
    # Score well below threshold (deficit beyond the margin) → genuine failure.
    d = _decide(_grounding(0.2, verdict=False), _complexity("small"), 0.6)
    assert d.escalate is True


def test_borderline_miss_with_weak_evidence_escalates() -> None:
    # Borderline grounding but low retrieval confidence → do not trust cheap model.
    d = _decide(_grounding(0.5, verdict=False), _complexity("small"), 0.2)
    assert d.escalate is True


def test_borderline_miss_on_complex_query_escalates() -> None:
    d = _decide(_grounding(0.5, verdict=False), _complexity("large"), 0.6)
    assert d.escalate is True


def test_refusal_on_weak_evidence_holds() -> None:
    d = _decide(_grounding(1.0, verdict=True, refusal=True), _complexity("small"), 0.2)
    assert d.escalate is False


def test_refusal_despite_strong_evidence_escalates() -> None:
    d = _decide(_grounding(1.0, verdict=True, refusal=True), _complexity("large"), 0.8)
    assert d.escalate is True
