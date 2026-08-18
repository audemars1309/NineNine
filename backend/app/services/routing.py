"""Cost-quality model router (multi-model, budget-aware).

Operates on a normalized list of enabled models (cloud and local alike), so no
routing logic is duplicated per provider. The policy is explainable: it derives a
required capability rank from query complexity, retrieval confidence, ambiguity,
and the quality threshold, then selects the cheapest eligible model — preferring
local/free execution when the budget is at risk, but NEVER dropping below the
rank required for reliability.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.services.analysis.complexity import ComplexityResult
from app.services.models_registry import ModelConfig, most_capable

_TIER_RANK = {"small": 1, "medium": 2, "large": 3}


@dataclass
class RoutingDecision:
    model: ModelConfig
    required_rank: int
    reasons: list[str] = field(default_factory=list)
    alternatives: list[dict] = field(default_factory=list)


def route(
    *,
    models: list[ModelConfig],
    complexity: ComplexityResult,
    retrieval_confidence: float,
    quality_threshold: float,
    budget_at_risk: bool = False,
    min_rank: int = 1,
    low_confidence_threshold: float = 0.35,
) -> RoutingDecision:
    if not models:
        raise ValueError("No enabled models available for routing.")

    max_rank = max(m.capability_rank for m in models)
    required = _TIER_RANK.get(complexity.recommended_model_tier, 1)
    reasons = [
        f"complexity {complexity.complexity_score:.2f} → tier "
        f"{complexity.recommended_model_tier}"
    ]

    if retrieval_confidence < low_confidence_threshold:
        required += 1
        reasons.append("low retrieval confidence → +1 tier")
    if complexity.ambiguity_score > 0.6:
        required += 1
        reasons.append("high ambiguity → +1 tier")
    if quality_threshold >= 0.8 and required < 2:
        required = 2
        reasons.append("high quality threshold → ≥ medium")

    required = max(min_rank, min(required, max_rank))

    eligible = [m for m in models if m.capability_rank >= required]
    if not eligible:
        eligible = [most_capable(models)]
    min_eligible = min(m.capability_rank for m in eligible)
    tier_candidates = [m for m in eligible if m.capability_rank == min_eligible]

    if budget_at_risk:
        reasons.append("budget at risk → prefer local/cheapest at required tier")
        local = [m for m in tier_candidates if m.is_local]
        pool = local or tier_candidates
    else:
        pool = tier_candidates
    selected = min(pool, key=lambda m: m.input_price_per_1k + m.output_price_per_1k)

    alternatives = [
        {
            "tier": m.tier,
            "model": m.model_name,
            "provider": m.provider,
            "is_local": m.is_local,
            "capability_rank": m.capability_rank,
            "selected": m.model_name == selected.model_name,
        }
        for m in sorted(models, key=lambda m: m.capability_rank)
    ]
    return RoutingDecision(
        model=selected, required_rank=required, reasons=reasons, alternatives=alternatives
    )
