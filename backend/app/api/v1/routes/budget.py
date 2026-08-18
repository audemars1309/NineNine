"""Budget configuration endpoints (per authenticated user)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import ApiResponse
from app.services.budget_service import compute_budget_state, get_or_create_budget

router = APIRouter(prefix="/budget", tags=["budget"])


class BudgetUpdate(BaseModel):
    daily_budget_usd: float | None = Field(default=None, ge=0)
    monthly_budget_usd: float | None = Field(default=None, ge=0)
    min_grounding: float | None = Field(default=None, ge=0, le=1)
    max_latency_ms: int | None = Field(default=None, ge=0)
    escalation_threshold: float | None = Field(default=None, ge=0, le=1)
    enabled: bool | None = None


def _config(budget) -> dict:
    return {
        "daily_budget_usd": budget.daily_budget_usd,
        "monthly_budget_usd": budget.monthly_budget_usd,
        "min_grounding": budget.min_grounding,
        "max_latency_ms": budget.max_latency_ms,
        "escalation_threshold": budget.escalation_threshold,
        "enabled": budget.enabled,
    }


@router.get("", response_model=ApiResponse[dict])
def get_budget(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> ApiResponse[dict]:
    budget = get_or_create_budget(db, user.id)
    return ApiResponse(
        message="ok",
        data={"config": _config(budget), "state": compute_budget_state(db, user.id)},
    )


@router.put("", response_model=ApiResponse[dict])
def update_budget(
    payload: BudgetUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ApiResponse[dict]:
    budget = get_or_create_budget(db, user.id)
    for field, value in payload.model_dump(exclude_none=True).items():
        setattr(budget, field, value)
    db.flush()
    return ApiResponse(
        message="Budget updated.",
        data={"config": _config(budget), "state": compute_budget_state(db, user.id)},
    )
