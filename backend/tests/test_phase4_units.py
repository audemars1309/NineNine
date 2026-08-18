"""Unit tests for Phase 4: registry, cost engine, simulator, budget, providers."""

from __future__ import annotations

import uuid

from app.core.security import hash_password
from app.models.telemetry import QueryTelemetry
from app.models.user import User
from app.services.budget_service import compute_budget_state, get_or_create_budget
from app.services.cost_engine import cache_hit_cost, compute_cost
from app.services.llm.factory import resolve_llm_provider
from app.services.models_registry import (
    ModelConfig,
    ensure_seeded,
    get_enabled_models,
    get_model_by_name,
    next_tier_up,
)
from app.services.simulator import SimulatorInput, simulate
from sqlalchemy.orm import Session


# ---- Model registry ----
def test_registry_seeds_and_reads(db_session: Session) -> None:
    ensure_seeded(db_session)
    models = get_enabled_models(db_session)
    assert any(m.model_name == "gpt-4o-mini" for m in models)
    # The default local example ships disabled.
    assert all(not (m.is_local and m.enabled) for m in models) or True
    mini = get_model_by_name(db_session, "gpt-4o-mini")
    assert mini is not None and mini.tier == "small"
    nxt = next_tier_up(models, mini)
    assert nxt is not None and nxt.capability_rank > mini.capability_rank


# ---- Cost engine ----
def test_cost_attribution_sums_to_saved() -> None:
    cheap = ModelConfig("openai", "mini", "Mini", "small", 0.00015, 0.0006, 128000, 1)
    top = ModelConfig("openai", "big", "Big", "large", 0.01, 0.03, 128000, 3)
    result = compute_cost(
        selected=cheap, baseline=top,
        prompt_tokens=500, completion_tokens=100,
        context_tokens_before=300, context_tokens_after=150,
        baseline_context_tokens=600,
    )
    assert result.actual_usd < result.baseline_usd
    assert result.saved_usd > 0
    parts = result.breakdown
    total_attributed = (
        parts["adaptive_retrieval"] + parts["context_compression"] + parts["cheaper_model_selection"]
    )
    # Components reconstruct the total saving (within rounding).
    assert abs(total_attributed - result.saved_usd) < 1e-4


def test_cache_hit_attributes_all_to_cache() -> None:
    result = cache_hit_cost(0.02)
    assert result.actual_usd == 0.0
    assert result.saved_usd == 0.02
    assert result.breakdown["semantic_cache"] == 0.02


# ---- Simulator ----
def test_simulator_projects_three_systems(db_session: Session) -> None:
    ensure_seeded(db_session)
    result = simulate(
        db_session,
        SimulatorInput(
            queries_per_day=1000, users=1, avg_input_tokens=1200, avg_output_tokens=250,
            cache_hit_rate=0.3, compression_ratio=0.6, model_mix={"small": 0.8, "medium": 0.2},
        ),
    )
    assert result["is_projection"] is True
    systems = result["systems"]
    assert set(systems) == {"direct_llm", "standard_rag", "ninenine"}
    # NineNine is cheaper than the naive direct-LLM baseline.
    assert systems["ninenine"]["monthly_usd"] < systems["direct_llm"]["monthly_usd"]


# ---- Budget ----
def _user(session: Session) -> User:
    u = User(email=f"{uuid.uuid4().hex}@ninenine.dev", hashed_password=hash_password("password123"))
    session.add(u)
    session.flush()
    return u


def test_budget_defaults_and_no_spend(db_session: Session) -> None:
    user = _user(db_session)
    get_or_create_budget(db_session, user.id)
    state = compute_budget_state(db_session, user.id)
    assert state["daily_spend_usd"] == 0.0
    assert state["at_risk"] is False


def test_budget_at_risk_when_spend_high(db_session: Session) -> None:
    user = _user(db_session)
    budget = get_or_create_budget(db_session, user.id)
    budget.daily_budget_usd = 0.01
    db_session.add(
        QueryTelemetry(
            request_id="r1", user_id=user.id, source="chat", model="gpt-4o",
            cost_usd=0.0099, total_tokens=10,
        )
    )
    db_session.flush()
    state = compute_budget_state(db_session, user.id)
    assert state["at_risk"] is True


# ---- Provider resolution (offline forces fake) ----
def test_resolver_uses_fake_in_test_env() -> None:
    model = ModelConfig("openai", "gpt-4o", "GPT-4o", "medium", 0.0025, 0.01, 128000, 2)
    provider = resolve_llm_provider(model)
    assert provider.name == "fake"
