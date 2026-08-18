"""Unit tests for embedding providers."""

from __future__ import annotations

from dataclasses import dataclass

import httpx
import pytest
from app.services.embeddings.base import EmbeddingError
from app.services.embeddings.fake_provider import FakeEmbeddingProvider
from app.services.embeddings.openai_provider import OpenAIEmbeddingProvider
from openai import APIConnectionError, APIError


# --------------------------------------------------------------------------- #
# Fake provider
# --------------------------------------------------------------------------- #
def test_fake_provider_dimension_and_determinism() -> None:
    provider = FakeEmbeddingProvider(dimension=16)
    a = provider.embed_texts(["hello", "world"])
    b = provider.embed_texts(["hello", "world"])
    assert len(a) == 2
    assert all(len(v) == 16 for v in a)
    assert a == b  # deterministic
    assert a[0] != a[1]  # different text -> different vector


def test_fake_provider_empty_input() -> None:
    assert FakeEmbeddingProvider(dimension=8).embed_texts([]) == []


# --------------------------------------------------------------------------- #
# OpenAI provider (stubbed client — no network)
# --------------------------------------------------------------------------- #
@dataclass
class _Item:
    index: int
    embedding: list[float]


@dataclass
class _Resp:
    data: list[_Item]


class _StubEmbeddings:
    def __init__(self, responses: list) -> None:
        self._responses = responses
        self.calls: list[dict] = []

    def create(self, *, model: str, input: list[str], dimensions: int):  # noqa: A002
        self.calls.append({"model": model, "input": list(input), "dimensions": dimensions})
        result = self._responses.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


class _StubClient:
    def __init__(self, embeddings: _StubEmbeddings) -> None:
        self.embeddings = embeddings


def _provider(stub: _StubEmbeddings, *, batch_size: int = 64) -> OpenAIEmbeddingProvider:
    provider = OpenAIEmbeddingProvider(
        api_key="test-key", model="text-embedding-3-small", dimension=4, batch_size=batch_size
    )
    provider._client = _StubClient(stub)  # type: ignore[assignment]
    return provider


def _req() -> httpx.Request:
    return httpx.Request("POST", "https://api.openai.com/v1/embeddings")


def test_openai_preserves_order_within_batch() -> None:
    # Batch response arrives out of order; provider realigns to input order.
    stub = _StubEmbeddings(
        [_Resp([_Item(1, [0.2] * 4), _Item(0, [0.1] * 4)])]  # reversed
    )
    provider = _provider(stub, batch_size=64)
    vectors = provider.embed_texts(["a", "b"])
    assert stub.calls[0]["dimensions"] == 4
    assert vectors[0] == [0.1] * 4  # "a"
    assert vectors[1] == [0.2] * 4  # "b"


def test_openai_batches_large_input() -> None:
    # 3 inputs, batch size 2 -> 2 API calls (sizes 2 and 1).
    stub = _StubEmbeddings(
        [
            _Resp([_Item(0, [0.1] * 4), _Item(1, [0.2] * 4)]),
            _Resp([_Item(0, [0.3] * 4)]),
        ]
    )
    provider = _provider(stub, batch_size=2)
    vectors = provider.embed_texts(["a", "b", "c"])
    assert len(stub.calls) == 2
    assert [len(c["input"]) for c in stub.calls] == [2, 1]
    assert len(vectors) == 3
    assert vectors[2] == [0.3] * 4


def test_openai_retries_then_succeeds(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("time.sleep", lambda _s: None)  # no real backoff wait
    stub = _StubEmbeddings(
        [
            APIConnectionError(request=_req()),
            _Resp([_Item(0, [0.9] * 4)]),
        ]
    )
    provider = _provider(stub)
    vectors = provider.embed_texts(["only"])
    assert vectors == [[0.9] * 4]
    assert len(stub.calls) == 2  # one failed, one succeeded


def test_openai_non_transient_error_raises_embedding_error() -> None:
    stub = _StubEmbeddings([APIError("boom", request=_req(), body=None)])
    provider = _provider(stub)
    with pytest.raises(EmbeddingError):
        provider.embed_texts(["x"])


def test_openai_count_mismatch_raises() -> None:
    # Returns fewer vectors than inputs -> must not return a misaligned result.
    stub = _StubEmbeddings([_Resp([_Item(0, [0.1] * 4)])])
    provider = _provider(stub, batch_size=64)
    with pytest.raises(EmbeddingError):
        provider.embed_texts(["a", "b"])


def test_openai_requires_api_key() -> None:
    with pytest.raises(EmbeddingError):
        OpenAIEmbeddingProvider(
            api_key="", model="text-embedding-3-small", dimension=4, batch_size=8
        )
