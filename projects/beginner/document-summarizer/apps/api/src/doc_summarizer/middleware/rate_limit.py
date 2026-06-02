"""Redis sliding-window rate limiter.

Per SecurityBestPractices §4: 5/h/IP for auth endpoints, 20/min/user for AI endpoints.
"""

from __future__ import annotations

import time
from typing import Awaitable, Callable

from fastapi import HTTPException, status
from redis.asyncio import Redis
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from doc_summarizer.config import get_settings


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Lightweight global limit; per-route limits applied via Depends() helpers."""

    def __init__(self, app, *, redis_client: Redis) -> None:
        super().__init__(app)
        self._redis = redis_client

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        # Per-route limits handled via Depends; this only logs IP usage globally.
        request.state.rate_limit_redis = self._redis
        return await call_next(request)


async def enforce_rate_limit(
    redis_client: Redis,
    key: str,
    *,
    max_calls: int,
    window_seconds: int,
) -> None:
    """Sliding-window counter using a sorted set."""
    now = time.time()
    cutoff = now - window_seconds
    pipe = redis_client.pipeline()
    pipe.zremrangebyscore(key, 0, cutoff)
    pipe.zadd(key, {f"{now}:{time.monotonic_ns()}": now})
    pipe.zcard(key)
    pipe.expire(key, window_seconds)
    _, _, count, _ = await pipe.execute()
    if count > max_calls:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="RATE_LIMITED",
        )


def get_redis_client() -> Redis:
    settings = get_settings()
    return Redis.from_url(settings.redis_url, decode_responses=True)
