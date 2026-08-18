"""Model registry endpoints.

Read access to the normalized registry (never exposes API keys). Toggling a
model's enabled flag is restricted to superusers.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.model_configuration import ModelConfiguration
from app.models.user import User
from app.schemas.common import ApiResponse
from app.services.models_registry import ensure_seeded

router = APIRouter(prefix="/models", tags=["models"])


class ModelUpdate(BaseModel):
    enabled: bool


def _public(m: ModelConfiguration) -> dict:
    return {
        "id": str(m.id),
        "provider": m.provider,
        "model_name": m.model_name,
        "display_name": m.display_name,
        "tier": m.tier,
        "input_price_per_1k": m.input_price_per_1k,
        "output_price_per_1k": m.output_price_per_1k,
        "context_window": m.context_window,
        "capability_rank": m.capability_rank,
        "is_local": m.is_local,
        "avg_latency_ms": m.avg_latency_ms,
        "enabled": m.enabled,
        "endpoint_configured": m.endpoint is not None,
    }


@router.get("", response_model=ApiResponse[list[dict]])
def list_models(
    db: Session = Depends(get_db), _: User = Depends(get_current_user)
) -> ApiResponse[list[dict]]:
    ensure_seeded(db)
    rows = db.execute(
        select(ModelConfiguration).order_by(ModelConfiguration.capability_rank)
    ).scalars().all()
    return ApiResponse(message="ok", data=[_public(m) for m in rows])


@router.patch("/{model_id}", response_model=ApiResponse[dict])
def update_model(
    model_id: uuid.UUID,
    payload: ModelUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ApiResponse[dict]:
    if not user.is_superuser:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only administrators can change models.")
    model = db.get(ModelConfiguration, model_id)
    if model is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Model not found.")
    model.enabled = payload.enabled
    db.flush()
    return ApiResponse(message="Model updated.", data=_public(model))
