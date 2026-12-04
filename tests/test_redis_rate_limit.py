"""Tests for the Redis rate limiter that need no running Redis server."""

import logging

from redis import Redis

from app.api import deps
from app.core.rate_limit import InMemoryRateLimiter, RedisRateLimiter


def _unreachable_redis() -> Redis:
    # Port 1 refuses connections immediately, which simulates "Redis is down".
    return Redis.from_url("redis://127.0.0.1:1/0", socket_connect_timeout=0.2)


def test_redis_down_fails_open_and_logs(caplog):
    limiter = RedisRateLimiter(_unreachable_redis(), limit=2, window_seconds=60, prefix="rl:test")

    with caplog.at_level(logging.WARNING):
        result = limiter.hit("1.2.3.4")

    assert result.allowed is True
    assert "failing open" in caplog.text


def test_without_redis_url_the_in_memory_limiter_is_used(monkeypatch):
    monkeypatch.setattr(deps, "get_redis_client", lambda: None)

    assert isinstance(deps.make_rate_limiter("client", 5, 60), InMemoryRateLimiter)


def test_with_a_redis_client_the_redis_limiter_is_used(monkeypatch):
    monkeypatch.setattr(deps, "get_redis_client", _unreachable_redis)

    assert isinstance(deps.make_rate_limiter("client", 5, 60), RedisRateLimiter)
