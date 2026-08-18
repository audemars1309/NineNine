"""Cost simulator — projected costs for Direct LLM vs Standard RAG vs NineNine.

Uses real configured model pricing from the registry. Results are clearly
labelled projections (not actual usage): they apply the user's assumptions
(cache hit rate, compression ratio, model mix) to the pricing model.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.services.models_registry import ModelConfig, get_enabled_models, most_capable


@dataclass
class SimulatorInput:
    queries_per_day: int
    users: int
    avg_input_tokens: int
    avg_output_tokens: int
    cache_hit_rate: float  # 0..1
    compression_ratio: float  # 0..1 (fraction of input tokens kept)
    model_mix: dict[str, float]  # tier -> fraction (small/medium/large)


def _by_tier(models: list[ModelConfig]) -> dict[str, ModelConfig]:
    out: dict[str, ModelConfig] = {}
    for m in sorted(models, key=lambda x: x.capability_rank):
        out.setdefault(m.tier, m)
    return out


def _weighted_cost(
    tiers: dict[str, ModelConfig], mix: dict[str, float], in_tokens: int, out_tokens: int
) -> float:
    total_weight = sum(mix.values()) or 1.0
    cost = 0.0
    for tier, weight in mix.items():
        model = tiers.get(tier)
        if model is None:
            continue
        cost += (weight / total_weight) * model.cost(in_tokens, out_tokens)
    return cost


def simulate(session: Session, params: SimulatorInput) -> dict:
    models = get_enabled_models(session)
    tiers = _by_tier(models)
    top = most_capable(models)
    mid = tiers.get("medium") or top

    total_queries_per_day = params.queries_per_day * max(1, params.users)

    # Per-query cost for each system.
    direct_pq = top.cost(params.avg_input_tokens, params.avg_output_tokens)
    standard_pq = mid.cost(params.avg_input_tokens, params.avg_output_tokens)
    nine_effective_in = int(params.avg_input_tokens * params.compression_ratio)
    nine_pq = (1 - params.cache_hit_rate) * _weighted_cost(
        tiers, params.model_mix, nine_effective_in, params.avg_output_tokens
    )

    def project(per_query: float) -> dict:
        daily = per_query * total_queries_per_day
        return {
            "per_query_usd": round(per_query, 6),
            "daily_usd": round(daily, 4),
            "monthly_usd": round(daily * 30, 2),
            "annual_usd": round(daily * 365, 2),
        }

    direct = project(direct_pq)
    standard = project(standard_pq)
    nine = project(nine_pq)

    return {
        "is_projection": True,
        "assumptions": {
            "total_queries_per_day": total_queries_per_day,
            "cache_hit_rate": params.cache_hit_rate,
            "compression_ratio": params.compression_ratio,
            "model_mix": params.model_mix,
        },
        "systems": {"direct_llm": direct, "standard_rag": standard, "ninenine": nine},
        "projected_savings": {
            "vs_direct_llm_monthly_usd": round(direct["monthly_usd"] - nine["monthly_usd"], 2),
            "vs_standard_rag_monthly_usd": round(standard["monthly_usd"] - nine["monthly_usd"], 2),
            "vs_direct_llm_pct": round(
                (direct["monthly_usd"] - nine["monthly_usd"]) / direct["monthly_usd"] * 100, 1
            ) if direct["monthly_usd"] > 0 else 0.0,
        },
    }
