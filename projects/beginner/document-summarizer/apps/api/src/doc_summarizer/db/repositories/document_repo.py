"""Document repository — tenant filter (`user_id`) enforced on every method."""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from doc_summarizer.db.models import Document, DocumentStatus


class DocumentRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, document: Document) -> Document:
        self.session.add(document)
        await self.session.flush()
        await self.session.refresh(document)
        return document

    async def get(self, doc_id: uuid.UUID, *, user_id: uuid.UUID) -> Document | None:
        result = await self.session.execute(
            select(Document).where(Document.id == doc_id, Document.user_id == user_id)
        )
        return result.scalar_one_or_none()

    async def get_by_checksum(
        self, checksum: str, *, user_id: uuid.UUID
    ) -> Document | None:
        result = await self.session.execute(
            select(Document).where(
                Document.checksum == checksum, Document.user_id == user_id
            )
        )
        return result.scalar_one_or_none()

    async def list_for_user(
        self, *, user_id: uuid.UUID, limit: int = 50, offset: int = 0
    ) -> Sequence[Document]:
        result = await self.session.execute(
            select(Document)
            .where(Document.user_id == user_id)
            .order_by(Document.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return result.scalars().all()

    async def update_status(
        self,
        doc_id: uuid.UUID,
        *,
        user_id: uuid.UUID,
        status: DocumentStatus,
        error_message: str | None = None,
    ) -> None:
        doc = await self.get(doc_id, user_id=user_id)
        if doc is None:
            return
        doc.status = status
        if error_message is not None:
            doc.error_message = error_message
        await self.session.flush()

    async def delete(self, doc_id: uuid.UUID, *, user_id: uuid.UUID) -> bool:
        doc = await self.get(doc_id, user_id=user_id)
        if doc is None:
            return False
        await self.session.delete(doc)
        await self.session.flush()
        return True
