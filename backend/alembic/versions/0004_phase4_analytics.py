"""model registry, telemetry, budgets, evaluation

Revision ID: 0004_phase4
Revises: 0003_conversations
Create Date: 2026-08-18

Adds Phase 4 entities: model_configurations (registry), query_telemetry (single
analytics source), budgets, evaluation_runs, evaluation_results.
"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_phase4"
down_revision: str | None = "0003_conversations"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _ts(*cols: sa.Column) -> list[sa.Column]:
    return [
        *cols,
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "model_configurations",
        *_ts(
            sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
            sa.Column("provider", sa.String(length=50), nullable=False),
            sa.Column("model_name", sa.String(length=150), nullable=False),
            sa.Column("display_name", sa.String(length=150), nullable=False),
            sa.Column("tier", sa.String(length=20), nullable=False),
            sa.Column("input_price_per_1k", sa.Float(), nullable=False),
            sa.Column("output_price_per_1k", sa.Float(), nullable=False),
            sa.Column("context_window", sa.Integer(), nullable=False),
            sa.Column("capability_rank", sa.Integer(), nullable=False),
            sa.Column("is_local", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("endpoint", sa.String(length=500), nullable=True),
            sa.Column("avg_latency_ms", sa.Integer(), nullable=True),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "query_telemetry",
        *_ts(
            sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
            sa.Column("request_id", sa.String(length=64), nullable=False),
            sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=True),
            sa.Column("knowledge_base_id", sa.Uuid(as_uuid=True), nullable=True),
            sa.Column("source", sa.String(length=20), nullable=False),
            sa.Column("query_features", sa.JSON(), nullable=True),
            sa.Column("model", sa.String(length=100), nullable=True),
            sa.Column("provider", sa.String(length=50), nullable=True),
            sa.Column("is_local", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("prompt_tokens", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("completion_tokens", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("total_tokens", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("cost_usd", sa.Float(), nullable=False, server_default="0"),
            sa.Column("baseline_cost_usd", sa.Float(), nullable=False, server_default="0"),
            sa.Column("latency_ms", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("grounding_score", sa.Float(), nullable=True),
            sa.Column("cache_hit", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("escalated", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("routing_reason", sa.Text(), nullable=True),
            sa.Column("savings_breakdown", sa.JSON(), nullable=True),
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["knowledge_base_id"], ["knowledge_bases.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_query_telemetry_request_id"), "query_telemetry", ["request_id"])
    op.create_index(op.f("ix_query_telemetry_user_id"), "query_telemetry", ["user_id"])
    op.create_index(op.f("ix_query_telemetry_knowledge_base_id"), "query_telemetry", ["knowledge_base_id"])
    op.create_index(op.f("ix_query_telemetry_model"), "query_telemetry", ["model"])

    op.create_table(
        "budgets",
        *_ts(
            sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
            sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
            sa.Column("daily_budget_usd", sa.Float(), nullable=False),
            sa.Column("monthly_budget_usd", sa.Float(), nullable=False),
            sa.Column("min_grounding", sa.Float(), nullable=False, server_default="0.6"),
            sa.Column("max_latency_ms", sa.Integer(), nullable=False, server_default="10000"),
            sa.Column("escalation_threshold", sa.Float(), nullable=False, server_default="0.6"),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id"),
    )
    op.create_index(op.f("ix_budgets_user_id"), "budgets", ["user_id"], unique=True)

    op.create_table(
        "evaluation_runs",
        *_ts(
            sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
            sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
            sa.Column("knowledge_base_id", sa.Uuid(as_uuid=True), nullable=False),
            sa.Column("name", sa.String(length=200), nullable=False),
            sa.Column("variant", sa.String(length=50), nullable=False),
            sa.Column("benchmark", sa.String(length=50), nullable=False),
            sa.Column("forced_model", sa.String(length=100), nullable=True),
            sa.Column("status", sa.String(length=20), nullable=False),
            sa.Column("total_questions", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("aggregates", sa.JSON(), nullable=True),
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["knowledge_base_id"], ["knowledge_bases.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_evaluation_runs_user_id"), "evaluation_runs", ["user_id"])
    op.create_index(op.f("ix_evaluation_runs_knowledge_base_id"), "evaluation_runs", ["knowledge_base_id"])

    op.create_table(
        "evaluation_results",
        *_ts(
            sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
            sa.Column("run_id", sa.Uuid(as_uuid=True), nullable=False),
            sa.Column("category", sa.String(length=50), nullable=False),
            sa.Column("question", sa.Text(), nullable=False),
            sa.Column("answer", sa.Text(), nullable=False),
            sa.Column("model", sa.String(length=100), nullable=True),
            sa.Column("prompt_tokens", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("completion_tokens", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("total_tokens", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("cost_usd", sa.Float(), nullable=False, server_default="0"),
            sa.Column("baseline_cost_usd", sa.Float(), nullable=False, server_default="0"),
            sa.Column("latency_ms", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("grounding_score", sa.Float(), nullable=True),
            sa.Column("citation_coverage", sa.Float(), nullable=True),
            sa.Column("retrieval_confidence", sa.Float(), nullable=True),
            sa.Column("cache_hit", sa.Boolean(), nullable=True),
            sa.Column("escalated", sa.Boolean(), nullable=True),
        ),
        sa.ForeignKeyConstraint(["run_id"], ["evaluation_runs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_evaluation_results_run_id"), "evaluation_results", ["run_id"])


def downgrade() -> None:
    op.drop_table("evaluation_results")
    op.drop_table("evaluation_runs")
    op.drop_table("budgets")
    op.drop_table("query_telemetry")
    op.drop_table("model_configurations")
