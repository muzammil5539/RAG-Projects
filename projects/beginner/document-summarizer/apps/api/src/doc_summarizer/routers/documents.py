"""Documents router — upload (multipart or URL), list, get, delete."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, HTTPException, Request, UploadFile, status

from doc_summarizer.db.repositories.document_repo import DocumentRepository
from doc_summarizer.deps import CurrentUser, DbSession
from doc_summarizer.middleware.rate_limit import enforce_rate_limit, get_redis_client
from doc_summarizer.schemas import (
    DocumentIngestUrlRequest,
    DocumentListResponse,
    DocumentOut,
)
from doc_summarizer.services import document_service, embedding_service

router = APIRouter(prefix="/documents", tags=["documents"])

_UPLOAD_LIMIT_MAX = 10
_UPLOAD_LIMIT_WINDOW = 3600  # 10 uploads per user per hour


async def _enforce_upload_limit(request: Request, current_user: CurrentUser) -> None:
    redis = get_redis_client()
    key = f"rl:upload:{current_user.id}"
    await enforce_rate_limit(redis, key, max_calls=_UPLOAD_LIMIT_MAX, window_seconds=_UPLOAD_LIMIT_WINDOW)


@router.post("", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile,
    current_user: CurrentUser,
    session: DbSession,
    request: Request,
) -> DocumentOut:
    await _enforce_upload_limit(request, current_user)
    data = await file.read()
    doc = await document_service.upload_document(
        session=session,
        user_id=current_user.id,
        organization_id=current_user.organization_id,
        filename=file.filename or "untitled",
        mime_type=file.content_type or "application/octet-stream",
        data=data,
    )
    await session.commit()
    return DocumentOut.model_validate(doc)


@router.post("/url", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def ingest_url(
    body: DocumentIngestUrlRequest,
    current_user: CurrentUser,
    session: DbSession,
    request: Request,
) -> DocumentOut:
    await _enforce_upload_limit(request, current_user)
    doc = await document_service.ingest_url_document(
        session=session,
        user_id=current_user.id,
        organization_id=current_user.organization_id,
        url=str(body.url),
        title=body.title,
    )
    await session.commit()
    return DocumentOut.model_validate(doc)


@router.get("", response_model=DocumentListResponse)
async def list_documents(
    current_user: CurrentUser,
    session: DbSession,
    limit: int = 50,
    offset: int = 0,
) -> DocumentListResponse:
    docs = await DocumentRepository(session).list_for_user(
        user_id=current_user.id, limit=min(limit, 200), offset=offset
    )
    return DocumentListResponse(items=[DocumentOut.model_validate(d) for d in docs])


@router.get("/{doc_id}", response_model=DocumentOut)
async def get_document(
    doc_id: uuid.UUID,
    current_user: CurrentUser,
    session: DbSession,
) -> DocumentOut:
    doc = await DocumentRepository(session).get(doc_id, user_id=current_user.id)
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    return DocumentOut.model_validate(doc)


@router.delete("/{doc_id}", status_code=status.HTTP_204_NO_CONTENT, response_model=None)
async def delete_document(
    doc_id: uuid.UUID,
    current_user: CurrentUser,
    session: DbSession,
) -> None:
    deleted = await DocumentRepository(session).delete(doc_id, user_id=current_user.id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    await session.commit()
    await embedding_service.delete_document_embeddings(
        user_id=current_user.id, doc_id=doc_id
    )
