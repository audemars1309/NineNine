"""ModelConfiguration: the configurable, DB-backed model registry.

Holds normalized metadata for every model the router may choose between,
independent of provider. Pricing lives here (never hardcoded in routing). Local
models set is_local and may carry their own OpenAI-compatible endpoint; their
prices represent an estimated local inference cost, distinguished by is_local.
"""

from __future__ import annotations

from sqlalchemy import Boolean, Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class ModelConfiguration(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "model_configurations"

    provider: Mapped[str] = mapped_column(String(50), nullable=False)
    model_name: Mapped[str] = mapped_column(String(150), nullable=False)
    display_name: Mapped[str] = mapped_column(String(150), nullable=False)
    tier: Mapped[str] = mapped_column(String(20), nullable=False)  # small|medium|large
    input_price_per_1k: Mapped[float] = mapped_column(Float, nullable=False)
    output_price_per_1k: Mapped[float] = mapped_column(Float, nullable=False)
    context_window: Mapped[int] = mapped_column(Integer, nullable=False, default=128000)
    capability_rank: Mapped[int] = mapped_column(Integer, nullable=False)
    is_local: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    endpoint: Mapped[str | None] = mapped_column(String(500), nullable=True)
    avg_latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
