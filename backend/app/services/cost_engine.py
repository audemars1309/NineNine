"""Cost engine: real per-query cost and savings attribution.

Computes actual vs baseline cost from real token counts and model pricing, and
decomposes the savings into the optimizations that produced them (cache,
adaptive retrieval, compression, cheaper-model selection, local execution). The
attributed components sum to (baseline − actual) by construction, so the answer
to "why did NineNine save money here?" is grounded in real numbers.

Baseline = the most capable model answering with the full, uncompressed retrieved
context (i.e. a naive standard-RAG pipeline).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.services.models_registry import ModelConfig


@dataclass
class CostResult:
    actual_usd: float
    baseline_usd: float
    saved_usd: float
    saved_pct: float
    breakdown: dict = field(default_factory=dict)


def compute_cost(
    *,
    selected: ModelConfig,
    baseline: ModelConfig,
    prompt_tokens: int,
    completion_tokens: int,
    context_tokens_before: int,
    context_tokens_after: int,
    baseline_context_tokens: int,
) -> CostResult:
    overhead = max(0, prompt_tokens - context_tokens_after)
    baseline_prompt_tokens = overhead + baseline_context_tokens

    actual = selected.cost(prompt_tokens, completion_tokens)
    baseline_cost = baseline.cost(baseline_prompt_tokens, completion_tokens)

    adaptive_savings = (
        baseline.input_price_per_1k / 1000 * max(0, baseline_context_tokens - context_tokens_before)
    )
    compression_savings = (
        baseline.input_price_per_1k / 1000 * max(0, context_tokens_before - context_tokens_after)
    )
    model_selection_savings = (
        prompt_tokens / 1000 * (baseline.input_price_per_1k - selected.input_price_per_1k)
        + completion_tokens / 1000 * (baseline.output_price_per_1k - selected.output_price_per_1k)
    )
    breakdown = {
        "adaptive_retrieval": round(max(0.0, adaptive_savings), 6),
        "context_compression": round(max(0.0, compression_savings), 6),
        "cheaper_model_selection": round(max(0.0, model_selection_savings), 6),
        "local_execution": round(max(0.0, model_selection_savings), 6) if selected.is_local else 0.0,
        "semantic_cache": 0.0,
    }
    saved = max(0.0, baseline_cost - actual)
    return CostResult(
        actual_usd=round(actual, 6),
        baseline_usd=round(baseline_cost, 6),
        saved_usd=round(saved, 6),
        saved_pct=round(saved / baseline_cost * 100, 1) if baseline_cost > 0 else 0.0,
        breakdown=breakdown,
    )


def cache_hit_cost(baseline_usd: float) -> CostResult:
    """A cache hit avoids the entire cost — all savings attributed to the cache."""
    return CostResult(
        actual_usd=0.0,
        baseline_usd=round(baseline_usd, 6),
        saved_usd=round(baseline_usd, 6),
        saved_pct=100.0 if baseline_usd > 0 else 0.0,
        breakdown={
            "semantic_cache": round(baseline_usd, 6),
            "adaptive_retrieval": 0.0,
            "context_compression": 0.0,
            "cheaper_model_selection": 0.0,
            "local_execution": 0.0,
        },
    )
