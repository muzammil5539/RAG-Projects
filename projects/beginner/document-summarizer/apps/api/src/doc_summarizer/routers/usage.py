"""Usage router — daily counters vs. configured limits."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter

from doc_summarizer.config import get_settings
from doc_summarizer.deps import CurrentUser, DbSession
from doc_summarizer.schemas import UsageResponse
from doc_summarizer.services.budget_service import get_today_usage

router = APIRouter(prefix="/usage", tags=["usage"])


@router.get("", response_model=UsageResponse)
async def get_usage(current_user: CurrentUser, session: DbSession) -> UsageResponse:
    settings = get_settings()
    usage = await get_today_usage(session, user_id=current_user.id)
    today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    return UsageResponse(
        date=today,
        requests=usage.requests if usage else 0,
        tokens=usage.tokens if usage else 0,
        cost_usd=usage.cost_usd if usage else 0.0,
        requests_limit=settings.max_requests_per_user_per_day,
        cost_limit_usd=settings.max_cost_per_user_per_day_usd,
    )
