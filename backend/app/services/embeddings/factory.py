"""Embedding provider factory.

Resolves the configured provider from settings. Callers (e.g. the document
processing service) import `get_embedding_provider` rather than a concrete class,
keeping the provider swappable and mockable.
"""

from __future__ import annotations

from app.core.config import settings
from app.services.embeddings.base import EmbeddingError, EmbeddingProvider
from app.services.embeddings.fake_provider import FakeEmbeddingProvider
from app.services.embeddings.openai_provider import OpenAIEmbeddingProvider


def get_embedding_provider() -> EmbeddingProvider:
    """Return the embedding provider configured via EMBEDDING_PROVIDER."""
    provider = settings.embedding_provider.lower()

    if provider == "openai":
        return OpenAIEmbeddingProvider(
            api_key=settings.openai_api_key,
            model=settings.embedding_model,
            dimension=settings.embedding_dim,
            batch_size=settings.embedding_batch_size,
        )
    if provider == "fake":
        return FakeEmbeddingProvider(dimension=settings.embedding_dim)

    raise EmbeddingError(f"Unknown embedding provider: {settings.embedding_provider!r}")
