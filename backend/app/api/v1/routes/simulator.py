"""Cost simulator endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import ApiResponse
from app.services.simulator import SimulatorInput, simulate

router = APIRouter(prefix="/simulator", tags=["simulator"])


class SimulateRequest(BaseModel):
    queries_per_day: int = Field(default=1000, ge=1, le=10_000_000)
    users: int = Field(default=1, ge=1, le=1_000_000)
    avg_input_tokens: int = Field(default=1200, ge=1, le=200_000)
    avg_output_tokens: int = Field(default=250, ge=1, le=200_000)
    cache_hit_rate: float = Field(default=0.3, ge=0, le=1)
    compression_ratio: float = Field(default=0.6, ge=0.05, le=1)
    model_mix: dict[str, float] = Field(default_factory=lambda: {"small": 0.7, "medium": 0.25, "large": 0.05})


@router.post("/estimate", response_model=ApiResponse[dict])
def estimate(
    payload: SimulateRequest,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> ApiResponse[dict]:
    result = simulate(db, SimulatorInput(**payload.model_dump()))
    return ApiResponse(message="ok", data=result)
