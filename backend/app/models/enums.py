"""Shared enumerations for ORM models."""

from __future__ import annotations

import enum

from sqlalchemy import Enum as SAEnum


class ProcessingStatus(str, enum.Enum):
    """Lifecycle of a document's ingestion pipeline.

    Stored as its string value so the DB column is human-readable and stable.
    """

    UPLOADED = "uploaded"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class MessageRole(str, enum.Enum):
    USER = "user"
    ASSISTANT = "assistant"


def _varchar_enum(enum_cls: type[enum.Enum], length: int) -> SAEnum:
    """A VARCHAR-backed enum column that round-trips to the enum on read.

    native_enum=False + create_constraint=False keeps the DDL a plain VARCHAR
    (matching the migrations' String columns) while the type's result processor
    still returns real enum members, avoiding string/enum identity bugs.
    """
    return SAEnum(
        enum_cls,
        native_enum=False,
        create_constraint=False,
        values_callable=lambda cls: [member.value for member in cls],
        length=length,
    )


def processing_status_type() -> SAEnum:
    return _varchar_enum(ProcessingStatus, 20)


def message_role_type() -> SAEnum:
    return _varchar_enum(MessageRole, 20)
