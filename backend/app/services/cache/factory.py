"""Semantic cache factory.

Uses Redis when reachable, otherwise falls back to an in-process cache (also used
by tests). The choice is made once per process; a Redis outage at startup degrades
gracefully to in-memory rather than failing the pipeline.
"""

from __future__ import annotations

from app.core.config import settings
from app.core.logging import get_logger
from app.services.cache.base import SemanticCache
from app.services.cache.memory_cache import InMemorySemanticCache

logger = get_logger("ninenine.cache")

_cache: SemanticCache | None = None


def get_semantic_cache() -> SemanticCache:
    global _cache
    if _cache is not None:
        return _cache

    if settings.ninenine_env != "test":
        try:
            import redis

            client = redis.Redis.from_url(settings.redis_url, socket_connect_timeout=1)
            client.ping()
            from app.services.cache.redis_cache import RedisSemanticCache

            _cache = RedisSemanticCache(client)
            logger.info("Semantic cache: Redis backend")
            return _cache
        except Exception:  # noqa: BLE001 - degrade gracefully
            logger.warning("Redis unavailable; semantic cache falling back to in-memory")

    _cache = InMemorySemanticCache()
    return _cache


def reset_semantic_cache() -> None:
    """Test helper: drop the process cache singleton."""
    global _cache
    _cache = None
