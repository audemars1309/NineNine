"""Aggregates all v1 routers under a single APIRouter mounted at /api/v1."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.routes import (
    auth,
    budget,
    chat,
    documents,
    evaluation,
    health,
    knowledge_bases,
    metrics,
    models,
    simulator,
    visualization,
    ws,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(metrics.router)
api_router.include_router(knowledge_bases.router)
api_router.include_router(documents.router)
api_router.include_router(chat.router)
api_router.include_router(models.router)
api_router.include_router(budget.router)
api_router.include_router(simulator.router)
api_router.include_router(evaluation.router)
api_router.include_router(visualization.router)
api_router.include_router(ws.router)
