"""Budget service — pre-flight checks against daily usage limits."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from doc_summarizer.config import get_settings
from doc_summarizer.db.models import UsageCounter


def _today_utc() -> datetime:
    return datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)


async def get_today_usage(
    session: AsyncSession, *, user_id: uuid.UUID
) -> UsageCounter | None:
    result = await session.execute(
        select(UsageCounter).where(
            UsageCounter.user_id == user_id,
            UsageCounter.date == _today_utc(),
        )
    )
    return result.scalar_one_or_none()


async def pre_flight_check(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    estimated_tokens: int,
    estimated_cost_usd: float,
) -> None:
    settings = get_settings()
    usage = await get_today_usage(session, user_id=user_id)
    current_requests = usage.requests if usage else 0
    current_cost = usage.cost_usd if usage else 0.0

    if current_requests >= settings.max_requests_per_user_per_day:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Daily request limit reached.",
        )

    if estimated_tokens > settings.max_tokens_per_request:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Estimated tokens {estimated_tokens} exceeds per-request limit "
            f"of {settings.max_tokens_per_request}.",
        )

    if (current_cost + estimated_cost_usd) > settings.max_cost_per_user_per_day_usd:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Daily cost limit would be exceeded.",
        )


async def increment_usage(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    tokens: int,
    cost_usd: float,
) -> None:
    today = _today_utc()
    usage = await get_today_usage(session, user_id=user_id)
    if usage is None:
        usage = UsageCounter(
            user_id=user_id,
            date=today,
            requests=0,
            tokens=0,
            cost_usd=0.0,
        )
        session.add(usage)
        await session.flush()

    usage.requests += 1
    usage.tokens += tokens
    usage.cost_usd += cost_usd
    await session.flush()
