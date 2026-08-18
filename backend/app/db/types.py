"""Portable embedding column type.

On PostgreSQL the column is a real pgvector ``vector(dim)`` — the production
target, with proper vector indexes created via migration. On other dialects
(SQLite, used by the offline test suite) it degrades to JSON so the full
ingestion pipeline — including chunk + embedding storage — can be exercised
without Postgres. Vector *similarity search* still requires pgvector and is
introduced in Phase 3.

SQLAlchemy uses the type returned by ``load_dialect_impl`` for both DDL and
bind/result processing, so no manual value conversion is needed here.
"""

from __future__ import annotations

from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import JSON
from sqlalchemy.types import TypeDecorator


class EmbeddingVector(TypeDecorator):
    """A vector column that is ``vector(dim)`` on Postgres, JSON elsewhere."""

    impl = JSON
    cache_ok = True

    def __init__(self, dimensions: int, **kwargs: Any) -> None:
        self.dimensions = dimensions
        super().__init__(**kwargs)

    def load_dialect_impl(self, dialect: Any) -> Any:
        if dialect.name == "postgresql":
            return dialect.type_descriptor(Vector(self.dimensions))
        return dialect.type_descriptor(JSON())
