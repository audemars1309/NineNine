"""Embedding provider protocol and shared error type."""

from __future__ import annotations

from typing import Protocol, runtime_checkable


class EmbeddingError(Exception):
    """Raised when an embedding provider fails to produce embeddings.

    Carries a user-safe message; provider-specific details are logged, not
    surfaced to clients.
    """


@runtime_checkable
class EmbeddingProvider(Protocol):
    """Turns text into fixed-dimension vectors."""

    @property
    def model(self) -> str:
        """Identifier of the embedding model (stored alongside each chunk)."""
        ...

    @property
    def dimension(self) -> int:
        """Vector dimension produced by this provider."""
        ...

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch of texts, returning one vector per input in order.

        Must raise EmbeddingError on failure and must never return a partial or
        misaligned result.
        """
