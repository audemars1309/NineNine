"""Budget management: per-user limits, real spending, and risk state.

Spending is computed from real query telemetry. The router consults the budget
state to prefer cheaper/local execution when at risk — but reliability is never
sacrificed to stay under budget.
"""

from __future__ import annotations

import datetime as dt
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.telemetry import Budget, QueryTelemetry


def get_or_create_budget(session: Session, user_id: uuid.UUID) -> Budget:
    budget = session.execute(
        select(Budget).where(Budget.user_id == user_id)
    ).scalar_one_or_none()
    if budget is None:
        budget = Budget(
            user_id=user_id,
            daily_budget_usd=settings.daily_budget_usd,
            monthly_budget_usd=settings.monthly_budget_usd,
            min_grounding=settings.grounding_threshold,
            max_latency_ms=settings.max_latency_ms,
            escalation_threshold=settings.grounding_threshold,
        )
        session.add(budget)
        session.flush()
    return budget


def _spend_since(session: Session, user_id: uuid.UUID, since: dt.datetime) -> float:
    stmt = select(func.coalesce(func.sum(QueryTelemetry.cost_usd), 0.0)).where(
        QueryTelemetry.user_id == user_id,
        QueryTelemetry.created_at >= since,
        QueryTelemetry.source == "chat",
    )
    return float(session.execute(stmt).scalar_one())


def compute_budget_state(session: Session, user_id: uuid.UUID) -> dict:
    budget = get_or_create_budget(session, user_id)
    now = dt.datetime.now(dt.UTC)
    start_of_day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    start_of_month = start_of_day.replace(day=1)

    daily_spend = _spend_since(session, user_id, start_of_day)
    monthly_spend = _spend_since(session, user_id, start_of_month)

    daily_util = daily_spend / budget.daily_budget_usd if budget.daily_budget_usd else 0.0
    monthly_util = (
        monthly_spend / budget.monthly_budget_usd if budget.monthly_budget_usd else 0.0
    )
    # Simple linear projection for the month based on the current daily rate.
    day_of_month = now.day
    projected_monthly = (monthly_spend / day_of_month) * 30 if day_of_month else monthly_spend

    at_risk = budget.enabled and (daily_util >= 0.9 or monthly_util >= 0.9)

    return {
        "enabled": budget.enabled,
        "daily_budget_usd": budget.daily_budget_usd,
        "monthly_budget_usd": budget.monthly_budget_usd,
        "daily_spend_usd": round(daily_spend, 6),
        "monthly_spend_usd": round(monthly_spend, 6),
        "daily_utilization": round(daily_util, 4),
        "monthly_utilization": round(monthly_util, 4),
        "projected_monthly_usd": round(projected_monthly, 6),
        "at_risk": at_risk,
        "min_grounding": budget.min_grounding,
        "max_latency_ms": budget.max_latency_ms,
    }
