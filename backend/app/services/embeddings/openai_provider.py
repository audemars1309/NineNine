"""OpenAI embedding provider.

Called only from the backend. The API key comes from settings (env), is never
logged, and is never exposed to the frontend. Requests are batched and retried
with exponential backoff on transient/rate-limit errors.
"""

from __future__ import annotations

import time

from openai import APIConnectionError, APIError, OpenAI, RateLimitError

from app.core.logging import get_logger
from app.services.embeddings.base import EmbeddingError

logger = get_logger("ninenine.embeddings")

_MAX_RETRIES = 4
_BASE_BACKOFF_SECONDS = 1.0


class OpenAIEmbeddingProvider:
    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        dimension: int,
        batch_size: int,
    ) -> None:
        if not api_key:
            raise EmbeddingError("OpenAI API key is not configured.")
        self._client = OpenAI(api_key=api_key)
        self._model = model
        self._dimension = dimension
        self._batch_size = max(1, batch_size)

    @property
    def model(self) -> str:
        return self._model

    @property
    def dimension(self) -> int:
        return self._dimension

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []

        vectors: list[list[float]] = []
        for start in range(0, len(texts), self._batch_size):
            batch = texts[start : start + self._batch_size]
            vectors.extend(self._embed_batch(batch))

        if len(vectors) != len(texts):
            # Defensive: never return a misaligned result.
            raise EmbeddingError("Embedding count did not match input count.")
        return vectors

    def _embed_batch(self, batch: list[str]) -> list[list[float]]:
        last_error: Exception | None = None
        for attempt in range(1, _MAX_RETRIES + 1):
            try:
                response = self._client.embeddings.create(
                    model=self._model,
                    input=batch,
                    dimensions=self._dimension,
                )
                # The API preserves input order in `data`, but sort defensively.
                ordered = sorted(response.data, key=lambda d: d.index)
                return [item.embedding for item in ordered]
            except (RateLimitError, APIConnectionError) as exc:
                last_error = exc
                backoff = _BASE_BACKOFF_SECONDS * (2 ** (attempt - 1))
                logger.warning(
                    "OpenAI embeddings transient error (attempt %d/%d), retrying in %.1fs: %s",
                    attempt,
                    _MAX_RETRIES,
                    backoff,
                    type(exc).__name__,
                )
                time.sleep(backoff)
            except APIError as exc:
                # Non-transient API error — do not retry.
                logger.error("OpenAI embeddings API error: %s", type(exc).__name__)
                raise EmbeddingError("The embedding service returned an error.") from exc

        logger.error("OpenAI embeddings failed after %d attempts.", _MAX_RETRIES)
        raise EmbeddingError(
            "The embedding service is temporarily unavailable."
        ) from last_error
