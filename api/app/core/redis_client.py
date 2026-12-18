"""Redis 客户端（缓存、分布式锁、限流、熔断状态）。"""

from __future__ import annotations

import redis

from app.core.config import settings

_redis: redis.Redis | None = None


def get_redis() -> redis.Redis:
    global _redis
    if _redis is None:
        _redis = redis.Redis.from_url(settings.redis_url, decode_responses=True)
    return _redis
