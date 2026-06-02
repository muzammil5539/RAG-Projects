"""Retention service — compute and reset purge_after timestamps."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from doc_summarizer.config import get_settings
from doc_summarizer.db.models import Document, Summary


def compute_purge_after() -> datetime:
    settings = get_settings()
    return datetime.now(timezone.utc) + timedelta(days=settings.retention_days)


async def reset_document_purge_after(
    session: AsyncSession, *, doc_id: uuid.UUID, user_id: uuid.UUID
) -> None:
    from doc_summarizer.db.repositories.document_repo import DocumentRepository

    doc = await DocumentRepository(session).get(doc_id, user_id=user_id)
    if doc is not None:
        doc.purge_after = compute_purge_after()
        await session.flush()


async def reset_summary_purge_after(
    session: AsyncSession, *, summary_id: uuid.UUID, user_id: uuid.UUID
) -> None:
    result = await session.execute(
        select(Summary).where(Summary.id == summary_id, Summary.user_id == user_id)
    )
    summary = result.scalar_one_or_none()
    if summary is not None:
        summary.purge_after = compute_purge_after()
        await session.flush()
