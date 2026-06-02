"""Summaries router — create, get, and SSE stream."""

from __future__ import annotations

import asyncio
import json
import uuid

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import StreamingResponse

from doc_summarizer.config import get_settings
from doc_summarizer.db.models import Summary, SummaryStatus, SummaryStrategy
from doc_summarizer.db.repositories.document_repo import DocumentRepository
from doc_summarizer.db.repositories.summary_repo import SummaryRepository
from doc_summarizer.db.session import async_session_factory
from doc_summarizer.deps import CurrentUser, DbSession
from doc_summarizer.schemas import CreateSummaryRequest, RoutingDecision, SummaryOut
from doc_summarizer.services import budget_service
from doc_summarizer.workers import tasks as worker_tasks

router = APIRouter(tags=["summaries"])

# SSE polling interval and max wait time (seconds)
_POLL_INTERVAL = 0.5
_STREAM_TIMEOUT = 300.0


@router.post(
    "/documents/{doc_id}/summaries",
    response_model=SummaryOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_summary(
    doc_id: uuid.UUID,
    body: CreateSummaryRequest,
    current_user: CurrentUser,
    session: DbSession,
) -> SummaryOut:
    doc = await DocumentRepository(session).get(doc_id, user_id=current_user.id)
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    settings = get_settings()

    # Budget pre-flight: estimate tokens + cost before queuing
    total_tokens = doc.token_count or 0
    from doc_summarizer.services.summarization_service import (
        _estimate_cost,
        _resolve_strategy,
    )

    effective = _resolve_strategy(SummaryStrategy(body.strategy), total_tokens)
    estimated_cost = _estimate_cost(
        effective, total_tokens, body.model or settings.default_intermediate_model
    )
    await budget_service.pre_flight_check(
        session,
        user_id=current_user.id,
        estimated_tokens=total_tokens,
        estimated_cost_usd=estimated_cost,
    )

    summary = Summary(
        document_id=doc_id,
        user_id=current_user.id,
        organization_id=current_user.organization_id,
        strategy=SummaryStrategy(body.strategy),
        model_primary=body.model or settings.default_intermediate_model,
        model_final=settings.default_final_model,
        length=body.length,
        params={
            "focus": body.focus,
            "custom_words": body.custom_words,
        },
    )
    summary = await SummaryRepository(session).create(summary)
    await session.commit()
    worker_tasks.summarize_document.delay(str(summary.id))
    return SummaryOut.model_validate(summary)


@router.get("/documents/{doc_id}/summaries/{summary_id}", response_model=SummaryOut)
async def get_summary(
    doc_id: uuid.UUID,
    summary_id: uuid.UUID,
    current_user: CurrentUser,
    session: DbSession,
) -> SummaryOut:
    summary = await SummaryRepository(session).get(summary_id, user_id=current_user.id)
    if summary is None or summary.document_id != doc_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Summary not found.")
    return SummaryOut.model_validate(summary)


@router.get("/documents/{doc_id}/summaries/{summary_id}/stream")
async def stream_summary(
    doc_id: uuid.UUID,
    summary_id: uuid.UUID,
    current_user: CurrentUser,
    session: DbSession,
) -> StreamingResponse:
    """Real SSE stream: polls DB until COMPLETED, then streams content_md word-by-word."""
    # Verify existence and ownership with the injected session before handing off
    summary = await SummaryRepository(session).get(summary_id, user_id=current_user.id)
    if summary is None or summary.document_id != doc_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Summary not found.")

    # Capture ids for use inside the async generator (injected session closes after return)
    _summary_id = summary_id
    _doc_id = doc_id
    _user_id = current_user.id

    async def _generate():
        deadline = asyncio.get_event_loop().time() + _STREAM_TIMEOUT

        while asyncio.get_event_loop().time() < deadline:
            async with async_session_factory() as poll_session:
                row = await SummaryRepository(poll_session).get(_summary_id, user_id=_user_id)

            if row is None:
                yield _sse({"error": "not_found"})
                return

            if row.status == SummaryStatus.COMPLETED:
                yield _sse({"status": "completed", "routing": row.routing_decision})

                if row.content_md:
                    words = row.content_md.split(" ")
                    for i in range(0, len(words), 8):
                        chunk = " ".join(words[i : i + 8])
                        yield _sse({"delta": chunk + " "})
                        await asyncio.sleep(0.02)

                yield _sse({"status": "done", "summary_id": str(_summary_id)})
                yield "data: [DONE]\n\n"
                return

            if row.status == SummaryStatus.FAILED:
                yield _sse({"status": "failed", "error": row.error_message})
                return

            # Still PENDING or RUNNING — send a heartbeat and wait
            yield _sse({"status": row.status.value})
            await asyncio.sleep(_POLL_INTERVAL)

        yield _sse({"status": "timeout"})

    return StreamingResponse(_generate(), media_type="text/event-stream")


def _sse(payload: dict) -> str:
    return f"data: {json.dumps(payload)}\n\n"
