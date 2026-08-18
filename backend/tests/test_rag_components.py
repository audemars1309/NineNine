"""Unit tests for RAG intelligence components."""

from __future__ import annotations

import uuid

from app.models.document_chunk import DocumentChunk
from app.services.analysis.complexity import analyze_complexity
from app.services.compression import compress_context
from app.services.grounding import verify_grounding
from app.services.models_registry import DEFAULT_MODELS, ModelConfig, next_tier_up
from app.services.retrieval.bm25 import bm25_search
from app.services.retrieval.fusion import reciprocal_rank_fusion
from app.services.retrieval.hybrid import (
    ScoredChunk,
    _compute_confidence,
    _method_agreement,
)
from app.services.routing import route

_MODELS = [ModelConfig(**spec) for spec in DEFAULT_MODELS if spec["enabled"]]


def _chunk(content: str, embedding: list[float] | None = None) -> DocumentChunk:
    c = DocumentChunk()
    c.id = uuid.uuid4()
    c.document_id = uuid.uuid4()
    c.content = content
    c.embedding = embedding or [0.0, 0.0, 0.0, 0.0]
    c.chunk_index = 0
    c.char_start = 0
    c.char_end = len(content)
    c.page_number = None
    return c


# ---- BM25 ----
def test_bm25_ranks_relevant_chunk_first() -> None:
    chunks = [
        _chunk("The refund period for electronics is 30 days."),
        _chunk("Our office is open on weekdays."),
        _chunk("Shipping is free above 999 rupees."),
    ]
    hits = bm25_search("refund period electronics", chunks, top_k=3)
    assert hits, "expected at least one hit"
    assert hits[0][0] == chunks[0].id


def test_bm25_empty_query_returns_nothing() -> None:
    assert bm25_search("", [_chunk("anything")], top_k=5) == []


# ---- Fusion ----
def test_rrf_rewards_agreement() -> None:
    a, b, c = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    vector = [(a, 0.9), (b, 0.8), (c, 0.1)]
    keyword = [(b, 5.0), (a, 4.0), (c, 0.5)]
    fused = reciprocal_rank_fusion(vector, keyword)
    # a and b appear near the top of both lists; c is last in both.
    assert fused[-1][0] == c


# ---- Complexity ----
def test_complexity_simple_vs_complex() -> None:
    simple = analyze_complexity("refund period?", min_depth=2, max_depth=8)
    complex_q = analyze_complexity(
        "Explain why the refund and warranty policies differ and how they interact "
        "for electronics versus clothing.",
        min_depth=2,
        max_depth=8,
    )
    assert simple.complexity_score < complex_q.complexity_score
    assert complex_q.recommended_retrieval_depth >= simple.recommended_retrieval_depth
    assert complex_q.recommended_model_tier in {"medium", "large"}


def test_enumeration_widens_depth_without_raising_tier() -> None:
    # "List all ..." questions need breadth to cover every item but not a stronger
    # model: depth increases, tier and complexity stay on the cheap path.
    plain = analyze_complexity("my projects", min_depth=2, max_depth=8)
    listed = analyze_complexity("list all my projects", min_depth=2, max_depth=8)
    assert listed.recommended_retrieval_depth > plain.recommended_retrieval_depth
    assert listed.recommended_model_tier == "small"


# ---- Grounding ----
def test_grounding_supported_answer_passes() -> None:
    passages = ["Electronics may be returned within 30 days for a full refund."]
    result = verify_grounding(
        answer="Electronics may be returned within 30 days for a refund. [1]",
        passages=passages,
        threshold=0.6,
        num_sources=1,
    )
    assert result.verdict is True
    assert result.grounding_score >= 0.6
    assert result.citation_coverage == 1.0


def test_grounding_unsupported_answer_fails() -> None:
    passages = ["Shipping is free above 999 rupees."]
    result = verify_grounding(
        answer="The moon is made of green cheese and orbits Jupiter.",
        passages=passages,
        threshold=0.6,
        num_sources=1,
    )
    assert result.verdict is False
    assert result.grounding_score < 0.6


def test_grounding_refusal_is_accepted() -> None:
    result = verify_grounding(
        answer="I could not find enough information in the provided documents.",
        passages=["unrelated text"],
        threshold=0.6,
        num_sources=1,
    )
    assert result.verdict is True
    assert result.is_refusal is True


def test_grounding_synthesises_across_passages() -> None:
    # An enumeration answer legitimately draws each fact from a different chunk;
    # grounding must credit support from the context as a whole (union), not
    # penalise the answer because no single passage holds the whole sentence.
    passages = [
        "The payments platform was built with React and Node.js.",
        "The analytics dashboard used Python and PostgreSQL.",
    ]
    result = verify_grounding(
        answer=(
            "You built the payments platform with React and Node.js [1]. "
            "You built the analytics dashboard with Python and PostgreSQL [2]."
        ),
        passages=passages,
        threshold=0.6,
        num_sources=2,
    )
    assert result.verdict is True
    assert result.grounding_score >= 0.6
    # Both passages contributed evidence.
    assert result.evidence_coverage == 1.0


def test_grounding_numbered_list_markers_do_not_dilute() -> None:
    # A numbered enumeration whose items are all supported must score high: the
    # "1."/"2." markers and the intro line must not count as unsupported claims.
    passages = [
        "I built a payments platform using React, Node.js and PostgreSQL.",
        "I built a recommendation engine using Python, PyTorch and Redis.",
        "I built an analytics dashboard using TypeScript, Next.js and BigQuery.",
    ]
    answer = (
        "Here are the projects. "
        "1. Payments platform using React, Node.js and PostgreSQL [1]. "
        "2. Recommendation engine using Python, PyTorch and Redis [2]. "
        "3. Analytics dashboard using TypeScript, Next.js and BigQuery [3]."
    )
    result = verify_grounding(answer=answer, passages=passages, threshold=0.6, num_sources=3)
    assert result.verdict is True
    assert result.grounding_score >= 0.6
    # Only the real claim sentences are counted, not the bare "1." "2." "3." markers.
    assert result.total_sentences <= 4
    assert result.evidence_coverage == 1.0


def test_grounding_numbered_list_still_flags_unsupported_item() -> None:
    # The segmentation fix must NOT inflate scores: a genuinely unsupported list
    # item is still counted against the score.
    passages = ["I built a payments platform using React, Node.js and PostgreSQL."]
    answer = (
        "1. Payments platform using React, Node.js and PostgreSQL [1]. "
        "2. The moon is made of green cheese and orbits Jupiter."
    )
    result = verify_grounding(answer=answer, passages=passages, threshold=0.6, num_sources=1)
    # Two real claims, one supported → score ~0.5, below threshold.
    assert result.total_sentences == 2
    assert result.supported_sentences == 1
    assert result.grounding_score < 0.6


def test_grounding_ignores_function_words() -> None:
    # Support must reflect content words; a sentence padded with stopwords whose
    # content terms are all present in context should still be graded as grounded.
    passages = ["Warranty covers manufacturing defects for 12 months."]
    result = verify_grounding(
        answer="The warranty covers manufacturing defects for 12 months. [1]",
        passages=passages,
        threshold=0.6,
        num_sources=1,
    )
    assert result.verdict is True
    assert result.grounding_score >= 0.6


# ---- Retrieval confidence (calibrated) ----
def _sc(score: float) -> ScoredChunk:
    return ScoredChunk(chunk=_chunk("x"), score=score)


def test_confidence_anchored_to_top_with_capped_bonuses() -> None:
    top = 0.6
    candidates = [_sc(top), _sc(0.5), _sc(0.4), _sc(0.2)]
    conf, signals = _compute_confidence(candidates, agreement=0.5)
    assert 0.0 <= conf <= 1.0
    # Never below the best-evidence score, never more than +0.20 above it.
    assert top <= conf <= top + 0.20
    assert set(signals) == {"top_score", "mean_head_score", "method_agreement", "separation"}


def test_confidence_rewards_method_agreement() -> None:
    candidates = [_sc(0.5), _sc(0.4), _sc(0.3)]
    low = _compute_confidence(candidates, agreement=0.0)[0]
    high = _compute_confidence(candidates, agreement=1.0)[0]
    # When vector and BM25 corroborate each other, confidence is higher.
    assert high > low


def test_method_agreement_jaccard() -> None:
    a, b, c, d = uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    vec = [(a, 0.9), (b, 0.8), (c, 0.7)]
    bm25 = [(b, 5.0), (c, 4.0), (d, 3.0)]
    # Shared {b, c} over union {a, b, c, d} = 0.5.
    assert _method_agreement(vec, bm25) == 0.5
    assert _method_agreement([], bm25) == 0.0


# ---- Routing ----
def test_router_picks_small_for_simple_query() -> None:
    complexity = analyze_complexity("refund period?", min_depth=2, max_depth=8)
    decision = route(models=_MODELS, complexity=complexity, retrieval_confidence=0.9, quality_threshold=0.6)
    assert decision.model.tier == "small"


def test_router_escalates_on_low_confidence() -> None:
    complexity = analyze_complexity("refund period?", min_depth=2, max_depth=8)
    low = route(models=_MODELS, complexity=complexity, retrieval_confidence=0.1, quality_threshold=0.6)
    high = route(models=_MODELS, complexity=complexity, retrieval_confidence=0.9, quality_threshold=0.6)
    assert low.model.capability_rank > high.model.capability_rank


def test_router_prefers_local_when_budget_at_risk() -> None:
    # A local free model at the same tier should win when the budget is at risk.
    complexity = analyze_complexity("refund period?", min_depth=2, max_depth=8)
    models = _MODELS + [
        ModelConfig(
            provider="local", model_name="gemma2", display_name="Gemma", tier="small",
            input_price_per_1k=0.0, output_price_per_1k=0.0, context_window=8192,
            capability_rank=1, is_local=True, enabled=True,
        )
    ]
    decision = route(
        models=models, complexity=complexity, retrieval_confidence=0.9,
        quality_threshold=0.6, budget_at_risk=True,
    )
    assert decision.model.is_local is True


def test_next_tier_up_and_ceiling() -> None:
    complexity = analyze_complexity("refund period?", min_depth=2, max_depth=8)
    small = route(models=_MODELS, complexity=complexity, retrieval_confidence=0.9, quality_threshold=0.6).model
    nxt = next_tier_up(_MODELS, small)
    assert nxt is not None and nxt.capability_rank > small.capability_rank


# ---- Compression ----
def test_compression_reduces_tokens_and_keeps_relevant() -> None:
    long_text = (
        "Electronics may be returned within 30 days for a full refund. "
        "The weather today is sunny. Our mascot is a friendly otter. "
        "Employees enjoy free coffee in the break room."
    )
    selected = [ScoredChunk(chunk=_chunk(long_text), score=0.9)]
    result = compress_context(selected, query="refund period electronics", enabled=True)
    assert result.tokens_after <= result.tokens_before
    assert "refund" in result.passages[0].text.lower()


def test_compression_disabled_is_passthrough() -> None:
    selected = [ScoredChunk(chunk=_chunk("some content here"), score=0.5)]
    result = compress_context(selected, query="content", enabled=False)
    assert result.tokens_after == result.tokens_before
    assert result.stats["enabled"] is False
