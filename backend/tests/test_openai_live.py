"""Opt-in live OpenAI embedding test.

Skipped by default so the suite never spends real API credits. To run it, set a
real key and the opt-in flag, e.g.:

    RUN_LIVE_OPENAI=1 OPENAI_API_KEY=sk-... EMBEDDING_MODEL=text-embedding-3-small \
        EMBEDDING_DIM=1536 pytest tests/test_openai_live.py

It verifies that the real provider returns vectors of the configured dimension.
"""

from __future__ import annotations

import os

import pytest
from app.services.embeddings.openai_provider import OpenAIEmbeddingProvider

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_LIVE_OPENAI") != "1" or not os.environ.get("OPENAI_API_KEY"),
    reason="Live OpenAI test disabled (set RUN_LIVE_OPENAI=1 and OPENAI_API_KEY to run).",
)


def test_live_openai_embeddings_have_expected_dimension() -> None:
    dim = int(os.environ.get("EMBEDDING_DIM", "1536"))
    provider = OpenAIEmbeddingProvider(
        api_key=os.environ["OPENAI_API_KEY"],
        model=os.environ.get("EMBEDDING_MODEL", "text-embedding-3-small"),
        dimension=dim,
        batch_size=16,
    )
    vectors = provider.embed_texts(["What is the refund period for electronics?"])
    assert len(vectors) == 1
    assert len(vectors[0]) == dim
