"""Evaluation Lab endpoints: benchmarks, variants, and runs."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.evaluation import EvaluationResult, EvaluationRun
from app.models.user import User
from app.repositories.knowledge_base_repository import KnowledgeBaseRepository
from app.schemas.common import ApiResponse
from app.services.evaluation import EvaluationRunner, list_benchmarks, list_variants

router = APIRouter(prefix="/evaluation", tags=["evaluation"])


class RunRequest(BaseModel):
    knowledge_base_id: uuid.UUID
    name: str = Field(min_length=1, max_length=200)
    variant: str
    benchmark: str = "support_policies"
    forced_model: str | None = None


def _run_public(run: EvaluationRun) -> dict:
    return {
        "id": str(run.id),
        "name": run.name,
        "variant": run.variant,
        "benchmark": run.benchmark,
        "forced_model": run.forced_model,
        "status": run.status,
        "total_questions": run.total_questions,
        "aggregates": run.aggregates,
        "knowledge_base_id": str(run.knowledge_base_id),
        "created_at": run.created_at.isoformat(),
    }


@router.get("/benchmarks", response_model=ApiResponse[list[dict]])
def benchmarks(_: User = Depends(get_current_user)) -> ApiResponse[list[dict]]:
    return ApiResponse(message="ok", data=list_benchmarks())


@router.get("/variants", response_model=ApiResponse[list[dict]])
def variants(_: User = Depends(get_current_user)) -> ApiResponse[list[dict]]:
    return ApiResponse(message="ok", data=list_variants())


@router.post("/runs", response_model=ApiResponse[dict], status_code=status.HTTP_201_CREATED)
def create_run(
    payload: RunRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ApiResponse[dict]:
    kb = KnowledgeBaseRepository(db).get_owned(kb_id=payload.knowledge_base_id, user_id=user.id)
    if kb is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Knowledge base not found.")
    try:
        run = EvaluationRunner(db).run(
            user_id=user.id, kb_id=kb.id, name=payload.name, variant=payload.variant,
            benchmark=payload.benchmark, forced_model=payload.forced_model,
        )
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc
    db.commit()
    return ApiResponse(message="Evaluation run completed.", data=_run_public(run))


@router.get("/runs", response_model=ApiResponse[list[dict]])
def list_runs(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> ApiResponse[list[dict]]:
    stmt = (
        select(EvaluationRun)
        .where(EvaluationRun.user_id == user.id)
        .order_by(EvaluationRun.created_at.desc())
    )
    runs = db.execute(stmt).scalars().all()
    return ApiResponse(message="ok", data=[_run_public(r) for r in runs])


@router.get("/runs/{run_id}", response_model=ApiResponse[dict])
def get_run(
    run_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ApiResponse[dict]:
    run = db.get(EvaluationRun, run_id)
    if run is None or run.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Evaluation run not found.")
    results = db.execute(
        select(EvaluationResult).where(EvaluationResult.run_id == run.id)
    ).scalars().all()
    data = _run_public(run)
    data["results"] = [
        {
            "category": r.category, "question": r.question, "answer": r.answer, "model": r.model,
            "total_tokens": r.total_tokens, "cost_usd": r.cost_usd,
            "baseline_cost_usd": r.baseline_cost_usd, "latency_ms": r.latency_ms,
            "grounding_score": r.grounding_score, "citation_coverage": r.citation_coverage,
            "cache_hit": r.cache_hit, "escalated": r.escalated,
        }
        for r in results
    ]
    return ApiResponse(message="ok", data=data)


@router.delete("/runs/{run_id}", response_model=ApiResponse[dict])
def delete_run(
    run_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ApiResponse[dict]:
    run = db.get(EvaluationRun, run_id)
    if run is None or run.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Evaluation run not found.")
    db.delete(run)
    return ApiResponse(message="Deleted.", data={"id": str(run_id)})
