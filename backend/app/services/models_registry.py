"""Model registry — normalized model metadata the router chooses between.

Backed by the `model_configurations` table (configurable pricing, tiers, local
vs cloud, endpoints, enabled flags), seeded with sensible defaults on first use.
Routing and the cost engine operate purely on the `ModelConfig` dataclass, so
adding a provider/model never touches routing logic.

Prices are USD per 1K tokens; for local models they represent an estimated local
inference cost (distinguished by is_local). Verify cloud prices against current
provider pricing before relying on absolute figures.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.model_configuration import ModelConfiguration


@dataclass(frozen=True)
class ModelConfig:
    provider: str
    model_name: str
    display_name: str
    tier: str
    input_price_per_1k: float
    output_price_per_1k: float
    context_window: int
    capability_rank: int
    is_local: bool = False
    endpoint: str | None = None
    avg_latency_ms: int | None = None
    enabled: bool = True

    def cost(self, prompt_tokens: int, completion_tokens: int) -> float:
        return (
            prompt_tokens / 1000 * self.input_price_per_1k
            + completion_tokens / 1000 * self.output_price_per_1k
        )


# Seed data: three real OpenAI cloud tiers + one disabled local example that
# demonstrates OpenAI-compatible local support without requiring any download.
DEFAULT_MODELS: list[dict] = [
    {
        "provider": "openai", "model_name": "gpt-4o-mini", "display_name": "GPT-4o mini",
        "tier": "small", "input_price_per_1k": 0.00015, "output_price_per_1k": 0.0006,
        "context_window": 128000, "capability_rank": 1, "is_local": False,
        "avg_latency_ms": 900, "enabled": True,
    },
    {
        "provider": "openai", "model_name": "gpt-4o", "display_name": "GPT-4o",
        "tier": "medium", "input_price_per_1k": 0.0025, "output_price_per_1k": 0.01,
        "context_window": 128000, "capability_rank": 2, "is_local": False,
        "avg_latency_ms": 1500, "enabled": True,
    },
    {
        "provider": "openai", "model_name": "gpt-4-turbo", "display_name": "GPT-4 Turbo",
        "tier": "large", "input_price_per_1k": 0.01, "output_price_per_1k": 0.03,
        "context_window": 128000, "capability_rank": 3, "is_local": False,
        "avg_latency_ms": 2500, "enabled": True,
    },
    {
        "provider": "local", "model_name": "gemma2", "display_name": "Gemma 2 (local)",
        "tier": "small", "input_price_per_1k": 0.0, "output_price_per_1k": 0.0,
        "context_window": 8192, "capability_rank": 1, "is_local": True,
        "endpoint": None, "avg_latency_ms": 1200, "enabled": False,
    },
]


def _to_config(row: ModelConfiguration) -> ModelConfig:
    return ModelConfig(
        provider=row.provider,
        model_name=row.model_name,
        display_name=row.display_name,
        tier=row.tier,
        input_price_per_1k=row.input_price_per_1k,
        output_price_per_1k=row.output_price_per_1k,
        context_window=row.context_window,
        capability_rank=row.capability_rank,
        is_local=row.is_local,
        endpoint=row.endpoint,
        avg_latency_ms=row.avg_latency_ms,
        enabled=row.enabled,
    )


def ensure_seeded(session: Session) -> None:
    """Populate the registry with defaults if it is empty."""
    exists = session.execute(select(ModelConfiguration.id).limit(1)).first()
    if exists:
        return
    for spec in DEFAULT_MODELS:
        session.add(ModelConfiguration(**spec))
    session.flush()


def get_all_models(session: Session) -> list[ModelConfig]:
    ensure_seeded(session)
    rows = session.execute(
        select(ModelConfiguration).order_by(ModelConfiguration.capability_rank)
    ).scalars().all()
    return [_to_config(r) for r in rows]


def get_enabled_models(session: Session) -> list[ModelConfig]:
    return [m for m in get_all_models(session) if m.enabled]


def get_model_by_name(session: Session, model_name: str) -> ModelConfig | None:
    return next((m for m in get_all_models(session) if m.model_name == model_name), None)


# ---- Pure helpers on a normalized model list (no DB) ----
_TIER_ORDER = {"small": 1, "medium": 2, "large": 3}


def cloud_models(models: list[ModelConfig]) -> list[ModelConfig]:
    return sorted((m for m in models if not m.is_local), key=lambda m: m.capability_rank)


def most_capable(models: list[ModelConfig]) -> ModelConfig:
    return sorted(models, key=lambda m: m.capability_rank)[-1]


def cheapest_at_or_above(models: list[ModelConfig], rank: int) -> ModelConfig:
    ordered = sorted(models, key=lambda m: (m.capability_rank, m.input_price_per_1k))
    eligible = [m for m in ordered if m.capability_rank >= rank]
    return eligible[0] if eligible else ordered[-1]


def next_tier_up(models: list[ModelConfig], current: ModelConfig) -> ModelConfig | None:
    higher = sorted(
        (m for m in models if m.capability_rank > current.capability_rank),
        key=lambda m: m.capability_rank,
    )
    return higher[0] if higher else None
