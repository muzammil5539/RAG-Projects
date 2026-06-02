"""Summary repository — tenant filter (`user_id`) enforced on every method."""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from doc_summarizer.db.models import Summary, SummaryStatus


class SummaryRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, summary: Summary) -> Summary:
        self.session.add(summary)
        await self.session.flush()
        await self.session.refresh(summary)
        return summary

    async def get(self, summary_id: uuid.UUID, *, user_id: uuid.UUID) -> Summary | None:
        result = await self.session.execute(
            select(Summary).where(
                Summary.id == summary_id, Summary.user_id == user_id
            )
        )
        return result.scalar_one_or_none()

    async def list_for_document(
        self,
        *,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
        limit: int = 20,
        offset: int = 0,
    ) -> Sequence[Summary]:
        result = await self.session.execute(
            select(Summary)
            .where(Summary.document_id == document_id, Summary.user_id == user_id)
            .order_by(Summary.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return result.scalars().all()

    async def update_status(
        self,
        summary_id: uuid.UUID,
        *,
        user_id: uuid.UUID,
        status: SummaryStatus,
        error_message: str | None = None,
    ) -> None:
        summary = await self.get(summary_id, user_id=user_id)
        if summary is None:
            return
        summary.status = status
        if error_message is not None:
            summary.error_message = error_message
        await self.session.flush()

    async def delete(self, summary_id: uuid.UUID, *, user_id: uuid.UUID) -> bool:
        summary = await self.get(summary_id, user_id=user_id)
        if summary is None:
            return False
        await self.session.delete(summary)
        await self.session.flush()
        return True
