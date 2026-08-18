"""QueryTelemetry and Budget models.

QueryTelemetry is the single analytics source of truth: one row per model
execution, from chat queries and evaluation runs alike. It powers the dashboard,
model analytics, budget spending, and future learned routing (the routing history).

Budget is per-user spend limits + quality/latency/escalation thresholds the
router consults.
"""

from __future__ import annotations

import uuid

from sqlalchemy import JSON, Boolean, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import Uuid

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class QueryTelemetry(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "query_telemetry"

    request_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=True
    )
    knowledge_base_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("knowledge_bases.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    source: Mapped[str] = mapped_column(String(20), nullable=False, default="chat")  # chat|eval

    # Query features (for future learned routing).
    query_features: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    # Model execution.
    model: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    provider: Mapped[str | None] = mapped_column(String(50), nullable=True)
    is_local: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    prompt_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cost_usd: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    baseline_cost_usd: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    # Quality / routing outcome.
    grounding_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    cache_hit: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    escalated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    routing_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    savings_breakdown: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class Budget(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "budgets"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )
    daily_budget_usd: Mapped[float] = mapped_column(Float, nullable=False)
    monthly_budget_usd: Mapped[float] = mapped_column(Float, nullable=False)
    min_grounding: Mapped[float] = mapped_column(Float, nullable=False, default=0.6)
    max_latency_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=10000)
    escalation_threshold: Mapped[float] = mapped_column(Float, nullable=False, default=0.6)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
