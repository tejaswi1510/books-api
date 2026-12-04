"""Rate limiting.

RateLimiter is an interface so the in-memory implementation can later be swapped
for a shared store (e.g. Redis) without touching the API layer.

InMemoryRateLimiter uses a *sliding window log*: it remembers the timestamp of each
recent request per key and allows a new one only if fewer than `limit` happened in
the last `window_seconds`. It is accurate (no burst at window boundaries) and cheap
for small limits. LIMITATION: state lives in this process only, so with several
uvicorn workers/servers each one enforces its own limit.

RedisRateLimiter keeps the same sliding-window idea in Redis, which every copy of the
API shares, so the limit holds no matter how many copies are running.
"""

import logging
import math
import threading
import time
import uuid
from abc import ABC, abstractmethod
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

from redis import Redis
from redis.exceptions import RedisError

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RateLimitResult:
    allowed: bool
    limit: int
    remaining: int
    retry_after: int  # whole seconds until a slot frees up (0 when allowed)


class RateLimiter(ABC):
    @abstractmethod
    def hit(self, key: str) -> RateLimitResult:
        """Record one request for `key` and say whether it is allowed."""


class InMemoryRateLimiter(RateLimiter):
    def __init__(
        self,
        limit: int,
        window_seconds: float,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._limit = limit
        self._window = window_seconds
        self._clock = clock  # injectable so tests can control time
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()
        self._last_prune = clock()

    def hit(self, key: str) -> RateLimitResult:
        now = self._clock()
        with self._lock:
            self._prune(now)
            queue = self._hits.setdefault(key, deque())
            cutoff = now - self._window
            while queue and queue[0] <= cutoff:
                queue.popleft()

            if len(queue) >= self._limit:
                retry_after = max(1, math.ceil(queue[0] + self._window - now))
                return RateLimitResult(False, self._limit, 0, retry_after)

            queue.append(now)
            return RateLimitResult(True, self._limit, self._limit - len(queue), 0)

    def _prune(self, now: float) -> None:
        """Occasionally drop keys with no recent activity so memory can't grow forever."""
        if now - self._last_prune < self._window:
            return
        self._last_prune = now
        cutoff = now - self._window
        stale = [k for k, q in self._hits.items() if not q or q[-1] <= cutoff]
        for k in stale:
            del self._hits[k]


# The whole check runs INSIDE Redis as one step, so two API copies can never both
# read "9 of 10 used" at the same moment and both let a request through.
# Redis' own clock is used, so the copies cannot disagree about what time it is.
_SLIDING_WINDOW_LUA = """
local t = redis.call('TIME')
local now_ms = tonumber(t[1]) * 1000 + math.floor(tonumber(t[2]) / 1000)
local window_ms = tonumber(ARGV[1])
local limit = tonumber(ARGV[2])
redis.call('ZREMRANGEBYSCORE', KEYS[1], 0, now_ms - window_ms)
local count = redis.call('ZCARD', KEYS[1])
if count >= limit then
  local oldest = redis.call('ZRANGE', KEYS[1], 0, 0, 'WITHSCORES')
  return {0, count, tonumber(oldest[2]) + window_ms - now_ms}
end
redis.call('ZADD', KEYS[1], now_ms, ARGV[3])
redis.call('PEXPIRE', KEYS[1], window_ms)
return {1, count + 1, 0}
"""


class RedisRateLimiter(RateLimiter):
    """Sliding-window limiter whose counters live in Redis (shared by every API copy).

    If Redis cannot be reached we FAIL OPEN: the request is allowed and a warning is
    logged. We chose availability over strictness, so a Redis outage does not take the
    whole API down. (The OpenAI spend cap is the one place you might choose to fail
    closed instead.)
    """

    def __init__(self, client: Redis, limit: int, window_seconds: float, prefix: str) -> None:
        self._limit = limit
        self._window_ms = int(window_seconds * 1000)
        self._prefix = prefix
        # Registering does not connect; the script is sent to Redis on first use.
        self._script = client.register_script(_SLIDING_WINDOW_LUA)

    def hit(self, key: str) -> RateLimitResult:
        try:
            raw = self._script(
                keys=[f"{self._prefix}:{key}"],
                args=[self._window_ms, self._limit, uuid.uuid4().hex],
            )
        except RedisError:
            logger.warning("Redis unavailable; rate limiter failing open", exc_info=True)
            return RateLimitResult(True, self._limit, self._limit, 0)

        allowed, count, retry_ms = (int(x) for x in raw)
        if not allowed:
            return RateLimitResult(False, self._limit, 0, max(1, math.ceil(retry_ms / 1000)))
        return RateLimitResult(True, self._limit, self._limit - count, 0)
