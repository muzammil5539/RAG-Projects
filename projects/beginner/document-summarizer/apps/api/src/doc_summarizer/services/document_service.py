"""Document service — upload validation, dedup, persistence, and ingest dispatch."""

from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from doc_summarizer.config import get_settings
from doc_summarizer.db.models import Document, DocumentStatus, SourceType
from doc_summarizer.db.repositories.document_repo import DocumentRepository
from doc_summarizer.workers import tasks as worker_tasks

_ALLOWED_MIME_TYPES = frozenset(
    {
        "application/pdf",
        "text/plain",
        "text/markdown",
        "text/html",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/msword",
    }
)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


async def upload_document(
    *,
    session: AsyncSession,
    user_id: uuid.UUID,
    organization_id: uuid.UUID | None,
    filename: str,
    mime_type: str,
    data: bytes,
) -> Document:
    settings = get_settings()

    if len(data) > settings.max_doc_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File size {len(data)} exceeds limit of {settings.max_doc_bytes} bytes.",
        )

    if mime_type not in _ALLOWED_MIME_TYPES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"MIME type '{mime_type}' is not supported.",
        )

    checksum = _sha256(data)
    repo = DocumentRepository(session)

    existing = await repo.get_by_checksum(checksum, user_id=user_id)
    if existing is not None:
        return existing

    doc = Document(
        user_id=user_id,
        organization_id=organization_id,
        title=filename,
        source_type=SourceType.UPLOAD,
        mime_type=mime_type,
        byte_size=len(data),
        raw_bytes=data,
        checksum=checksum,
        status=DocumentStatus.PENDING,
        pii_detected=False,
        purge_after=datetime.now(timezone.utc) + timedelta(days=settings.retention_days),
    )
    doc = await repo.create(doc)
    worker_tasks.ingest_document.delay(str(doc.id))
    return doc


async def ingest_url_document(
    *,
    session: AsyncSession,
    user_id: uuid.UUID,
    organization_id: uuid.UUID | None,
    url: str,
    title: str | None,
) -> Document:
    settings = get_settings()
    checksum = _sha256(url.encode())
    repo = DocumentRepository(session)

    existing = await repo.get_by_checksum(checksum, user_id=user_id)
    if existing is not None:
        return existing

    doc = Document(
        user_id=user_id,
        organization_id=organization_id,
        title=title or url,
        source_type=SourceType.URL,
        source_url=url,
        mime_type="text/html",
        byte_size=0,
        raw_bytes=None,
        checksum=checksum,
        status=DocumentStatus.PENDING,
        pii_detected=False,
        purge_after=datetime.now(timezone.utc) + timedelta(days=settings.retention_days),
    )
    doc = await repo.create(doc)
    worker_tasks.ingest_document.delay(str(doc.id))
    return doc
