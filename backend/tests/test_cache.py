"""Unit tests for the semantic cache (in-memory backend)."""

from __future__ import annotations

import uuid

from app.services.cache.memory_cache import InMemorySemanticCache


def _store(cache: InMemorySemanticCache, kb, sig, query, emb, answer="cached answer") -> None:
    cache.store(
        kb_id=kb,
        signature=sig,
        query=query,
        query_embedding=emb,
        answer=answer,
        metadata={"model": "gpt-4o-mini", "baseline_cost_usd": 0.01},
    )


def test_hit_above_threshold() -> None:
    cache = InMemorySemanticCache()
    kb, sig = uuid.uuid4(), "sig1"
    _store(cache, kb, sig, "refund period", [1.0, 0.0, 0.0])
    hit = cache.lookup(
        kb_id=kb, signature=sig, query_embedding=[0.99, 0.01, 0.0], threshold=0.9
    )
    assert hit is not None
    assert hit.answer == "cached answer"
    assert hit.hit_count == 1


def test_miss_below_threshold() -> None:
    cache = InMemorySemanticCache()
    kb, sig = uuid.uuid4(), "sig1"
    _store(cache, kb, sig, "refund period", [1.0, 0.0, 0.0])
    hit = cache.lookup(
        kb_id=kb, signature=sig, query_embedding=[0.0, 1.0, 0.0], threshold=0.9
    )
    assert hit is None


def test_signature_change_invalidates() -> None:
    cache = InMemorySemanticCache()
    kb = uuid.uuid4()
    _store(cache, kb, "old-sig", "refund period", [1.0, 0.0, 0.0])
    # Same query, but the KB content signature changed -> no hit.
    hit = cache.lookup(
        kb_id=kb, signature="new-sig", query_embedding=[1.0, 0.0, 0.0], threshold=0.9
    )
    assert hit is None


def test_explicit_invalidate() -> None:
    cache = InMemorySemanticCache()
    kb, sig = uuid.uuid4(), "sig1"
    _store(cache, kb, sig, "refund period", [1.0, 0.0, 0.0])
    cache.invalidate(kb)
    hit = cache.lookup(
        kb_id=kb, signature=sig, query_embedding=[1.0, 0.0, 0.0], threshold=0.9
    )
    assert hit is None
