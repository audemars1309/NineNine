"""SQLAlchemy declarative base and shared column mixins.

Models across the app inherit `Base` (for a single shared metadata / registry)
and typically `UUIDPrimaryKeyMixin` + `TimestampMixin`.

Importing this module does NOT open a database connection.
"""

from __future__ import annotations

import datetime as dt
import uuid

from sqlalchemy import DateTime, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import Uuid


class Base(DeclarativeBase):
    """Shared declarative base holding the app's metadata/registry."""


class UUIDPrimaryKeyMixin:
    """A UUID primary key generated application-side for portability.

    Using client-generated UUIDs keeps ids available before flush and avoids
    coupling to a specific database default function.
    """

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )


class TimestampMixin:
    """created_at / updated_at columns maintained by the database."""

    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
