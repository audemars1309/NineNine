"""Semantic answer cache (Redis, with an in-memory fallback)."""

from app.services.cache.base import CacheHit, SemanticCache
from app.services.cache.factory import get_semantic_cache

__all__ = ["CacheHit", "SemanticCache", "get_semantic_cache"]
