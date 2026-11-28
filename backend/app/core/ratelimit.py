"""Distributed fixed-window rate limiting backed by Redis.

Used automatically when Redis is reachable, so limits hold across replicas.
Falls back to the in-process limiter in ``middleware.py`` when Redis is not
available (single-process development).
"""

from __future__ import annotations

import logging
import time

from app.core.config import settings

logger = logging.getLogger("athena.ratelimit")

WINDOW_SCRIPT = """
local current = redis.call('INCR', KEYS[1])
if current == 1 then
  redis.call('EXPIRE', KEYS[1], ARGV[1])
end
local ttl = redis.call('TTL', KEYS[1])
return {current, ttl}
"""


class RedisRateLimiter:
    def __init__(self, url: str | None = None) -> None:
        import redis

        self.client = redis.Redis.from_url(
            url or settings.redis_url, socket_connect_timeout=2, socket_timeout=2, decode_responses=True
        )
        self.client.ping()
        self._script = self.client.register_script(WINDOW_SCRIPT)

    def hit(self, key: str, limit: int, window: int) -> tuple[bool, int]:
        bucket = f"athena:rl:{key}:{int(time.time() // window)}"
        count, ttl = self._script(keys=[bucket], args=[window])
        count = int(count)
        ttl = int(ttl) if ttl and int(ttl) > 0 else window
        return count <= limit, ttl if count > limit else 0


def build_limiter() -> RedisRateLimiter | None:
    try:
        limiter = RedisRateLimiter()
        logger.info("distributed rate limiting enabled (Redis)")
        return limiter
    except Exception as exc:  # noqa: BLE001 - Redis is optional
        logger.info("Redis rate limiting unavailable (%s); using in-process limiter", exc)
        return None
