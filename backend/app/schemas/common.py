"""Shared response envelopes.

The spec mandates a consistent response structure across every endpoint:
    success -> { status, message, data }
    failure -> { status, message, error, details }

`ApiResponse` is generic over its `data` payload so responses stay typed.
"""

from __future__ import annotations

from typing import Generic, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class ApiResponse(BaseModel, Generic[T]):
    """Standard success envelope."""

    status: str = "success"
    message: str = ""
    data: T | None = None


class ErrorResponse(BaseModel):
    """Standard failure envelope (used by the global exception handlers)."""

    status: str = "error"
    message: str
    error: str
    details: dict | list | None = None
