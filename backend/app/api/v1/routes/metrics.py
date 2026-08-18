"""Analytics endpoints — real aggregates over query telemetry.

Everything is computed from actual recorded QueryTelemetry (chat source only, so
evaluation runs don't inflate usage stats). With no queries yet, aggregates are
truthfully zero / null; never fabricated.
"""

from __future__ import annotations

import datetime as dt
import uuid

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.telemetry import QueryTelemetry
from app.models.user import User
from app.schemas.common import ApiResponse
from app.services.budget_service import compute_budget_state

router = APIRouter(prefix="/metrics", tags=["metrics"])


def _chat_rows(db: Session, user_id: uuid.UUID) -> list[QueryTelemetry]:
    stmt = select(QueryTelemetry).where(
        QueryTelemetry.user_id == user_id, QueryTelemetry.source == "chat"
    )
    return list(db.execute(stmt).scalars().all())


def _mean(values: list[float]) -> float | None:
    return round(sum(values) / len(values), 4) if values else None


@router.get("/overview", response_model=ApiResponse[dict])
def overview(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> ApiResponse[dict]:
    rows = _chat_rows(db, user.id)
    n = len(rows)
    avoided = sum(1 for r in rows if r.cache_hit)
    total_cost = sum(r.cost_usd for r in rows)
    baseline_cost = sum(r.baseline_cost_usd for r in rows)
    saved = max(0.0, baseline_cost - total_cost)

    # Savings attribution totals.
    attribution: dict[str, float] = {}
    for r in rows:
        for k, v in (r.savings_breakdown or {}).items():
            attribution[k] = round(attribution.get(k, 0.0) + (v or 0.0), 6)

    # Retrieval / compression from feature summaries.
    feats = [r.query_features or {} for r in rows if not r.cache_hit and r.query_features]
    tokens_before = sum(f.get("tokens_before", 0) for f in feats)
    tokens_after = sum(f.get("tokens_after", 0) for f in feats)

    model_dist: dict[str, int] = {}
    provider_dist: dict[str, int] = {}
    local = cloud = 0
    for r in rows:
        if r.cache_hit or not r.model:
            continue
        model_dist[r.model] = model_dist.get(r.model, 0) + 1
        if r.provider:
            provider_dist[r.provider] = provider_dist.get(r.provider, 0) + 1
        if r.is_local:
            local += 1
        else:
            cloud += 1

    groundings = [float(g) for g in (r.grounding_score for r in rows) if g is not None]
    latencies = [r.latency_ms for r in rows]
    confidences = [float(v) for v in (f.get("retrieval_confidence") for f in feats) if v is not None]
    selected = [float(f.get("selected_chunks", 0)) for f in feats]
    citation_cov = [float(v) for v in (f.get("citation_coverage") for f in feats) if v is not None]

    data = {
        "generated_at": dt.datetime.now(dt.UTC).isoformat(),
        "telemetry_available": n > 0,
        "totals": {
            "total_queries": n,
            "total_llm_calls": n - avoided,
            "llm_calls_avoided": avoided,
            "total_tokens": sum(r.total_tokens for r in rows),
            "input_tokens": sum(r.prompt_tokens for r in rows),
            "output_tokens": sum(r.completion_tokens for r in rows),
            "tokens_saved": max(0, tokens_before - tokens_after),
        },
        "cost": {
            "total_cost_usd": round(total_cost, 6),
            "baseline_cost_usd": round(baseline_cost, 6),
            "cost_saved_usd": round(saved, 6),
            "savings_pct": round(saved / baseline_cost * 100, 1) if baseline_cost > 0 else 0.0,
            "avg_cost_per_query_usd": round(total_cost / n, 6) if n else 0.0,
            "attribution": attribution,
        },
        "models": {
            "model_distribution": model_dist,
            "provider_distribution": provider_dist,
            "local": local,
            "cloud": cloud,
            "escalation_rate": round(sum(1 for r in rows if r.escalated) / n, 3) if n else 0.0,
        },
        "cache": {
            "hit_rate": round(avoided / n, 3) if n else 0.0,
            "misses": n - avoided,
            "calls_avoided": avoided,
        },
        "retrieval": {
            "avg_selected_chunks": _mean(selected) if selected else None,
            "avg_confidence": _mean(confidences) if confidences else None,
        },
        "compression": {
            "tokens_before": tokens_before,
            "tokens_after": tokens_after,
            "ratio": round(tokens_after / tokens_before, 3) if tokens_before else None,
        },
        "quality": {
            "avg_grounding_score": _mean(groundings) if groundings else None,
            "avg_citation_coverage": _mean(citation_cov) if citation_cov else None,
            "avg_latency_ms": round(sum(latencies) / n) if n else None,
        },
    }
    return ApiResponse(message="ok", data=data)


@router.get("/models", response_model=ApiResponse[list[dict]])
def model_analytics(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> ApiResponse[list[dict]]:
    by_model: dict[str, list[QueryTelemetry]] = {}
    for r in _chat_rows(db, user.id):
        if r.cache_hit or r.model is None:
            continue
        by_model.setdefault(r.model, []).append(r)

    table = []
    for model, items in sorted(by_model.items()):
        groundings = [float(g) for g in (i.grounding_score for i in items) if g is not None]
        table.append({
            "model": model,
            "provider": items[0].provider,
            "is_local": items[0].is_local,
            "queries": len(items),
            "avg_cost_usd": round(sum(i.cost_usd for i in items) / len(items), 6),
            "avg_latency_ms": round(sum(i.latency_ms for i in items) / len(items)),
            "avg_grounding": _mean(groundings) if groundings else None,
            "escalation_rate": round(sum(1 for i in items if i.escalated) / len(items), 3),
        })
    return ApiResponse(message="ok", data=table)


@router.get("/budget", response_model=ApiResponse[dict])
def budget_status(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> ApiResponse[dict]:
    return ApiResponse(message="ok", data=compute_budget_state(db, user.id))
