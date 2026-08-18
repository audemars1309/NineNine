"""Deterministic offline embedding provider.

This is NOT a stand-in for real AI output in production. It exists so the full
ingestion pipeline (extract -> chunk -> embed -> store) can run offline in the
test suite and in local development without an API key. It is selected only when
`EMBEDDING_PROVIDER=fake` is set explicitly; production uses OpenAI.

Vectors are derived deterministically from the text hash and L2-normalized, so
identical text always yields identical vectors — enough to exercise storage,
alignment, and downstream wiring without asserting semantic quality.
"""

from __future__ import annotations

import hashlib
import math


class FakeEmbeddingProvider:
    def __init__(self, *, dimension: int, model: str = "fake-deterministic") -> None:
        self._dimension = dimension
        self._model = model

    @property
    def model(self) -> str:
        return self._model

    @property
    def dimension(self) -> int:
        return self._dimension

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_one(text) for text in texts]

    def _embed_one(self, text: str) -> list[float]:
        # Expand a hash into `dimension` pseudo-random floats deterministically.
        values: list[float] = []
        counter = 0
        while len(values) < self._dimension:
            digest = hashlib.sha256(f"{counter}:{text}".encode()).digest()
            for i in range(0, len(digest), 4):
                if len(values) >= self._dimension:
                    break
                # Map 4 bytes to a float in [-1, 1).
                n = int.from_bytes(digest[i : i + 4], "big")
                values.append((n / 2**31) - 1.0)
            counter += 1

        norm = math.sqrt(sum(v * v for v in values)) or 1.0
        return [v / norm for v in values]
