"""Embedding provider abstraction.

The rest of the app depends only on the EmbeddingProvider protocol and the
`get_embedding_provider` factory — never on a concrete provider or SDK. This is
the seam that lets the embedding backend (OpenAI, local, ...) change without
touching the ingestion pipeline.
"""

from app.services.embeddings.base import EmbeddingError, EmbeddingProvider
from app.services.embeddings.factory import get_embedding_provider

__all__ = ["EmbeddingProvider", "EmbeddingError", "get_embedding_provider"]
