"""Celery tasks.

Phase 2: purge_expired_data (live), ingest/summarize/evaluate stubs.
Phase 3: ingest_document fully implemented (load → PII → chunk → embed).
Phase 4: summarize_document and evaluate_summary fully implemented.
"""

from __future__ import annotations

import atexit
import asyncio
import logging
import re
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import delete, select

from doc_summarizer.db.models import (
    AuditLog,
    Chunk,
    Document,
    DocumentStatus,
    Eval,
    Summary,
    SummaryStatus,
)
from doc_summarizer.db.session import async_session_factory
from doc_summarizer.workers.celery_app import celery_app

logger = logging.getLogger(__name__)

_worker_loop: asyncio.AbstractEventLoop | None = None


def _close_worker_loop() -> None:
    global _worker_loop
    if _worker_loop is not None and not _worker_loop.is_closed():
        _worker_loop.close()
    _worker_loop = None


def _run_in_worker_loop(coro: Any) -> Any:
    """Run async Celery task bodies on a stable per-process event loop.

    Celery prefork workers execute many tasks per process. Re-creating a new
    event loop via asyncio.run() per task can invalidate pooled asyncpg
    connections that are bound to the previous loop.
    """
    global _worker_loop
    if _worker_loop is None or _worker_loop.is_closed():
        _worker_loop = asyncio.new_event_loop()
        asyncio.set_event_loop(_worker_loop)
    return _worker_loop.run_until_complete(coro)


atexit.register(_close_worker_loop)

# Strips <script> blocks and inline JS event handler attributes from markdown/HTML
_SCRIPT_RE = re.compile(r"<script[^>]*>.*?</script>", re.IGNORECASE | re.DOTALL)
_EVENT_HANDLER_RE = re.compile(r"\s+on\w+\s*=\s*(?:\"[^\"]*\"|'[^']*'|\S+)", re.IGNORECASE)


def _sanitize_md(text: str) -> str:
    text = _SCRIPT_RE.sub("", text)
    text = _EVENT_HANDLER_RE.sub("", text)
    return text


# ── Retention purge ───────────────────────────────────────────────────────────


async def _purge() -> dict[str, int]:
    now = datetime.now(timezone.utc)
    async with async_session_factory() as session:
        async with session.begin():
            doc_result = await session.execute(
                delete(Document).where(Document.purge_after <= now)
            )
            audit_result = await session.execute(
                delete(AuditLog).where(AuditLog.purge_after <= now)
            )
        return {
            "documents_deleted": doc_result.rowcount or 0,
            "audit_logs_deleted": audit_result.rowcount or 0,
        }


@celery_app.task(name="doc_summarizer.workers.tasks.purge_expired_data")
def purge_expired_data() -> dict[str, int]:
    """Locked decision D12: 12-week retention. Sunday 02:00 UTC."""
    result = _run_in_worker_loop(_purge())
    logger.info("retention purge complete", extra=result)
    return result


# ── Ingest pipeline ───────────────────────────────────────────────────────────


async def _ingest(document_id: str) -> str:
    from doc_summarizer.services import (
        chunking_service,
        embedding_service,
        ingestion_service,
        pii_service,
    )

    doc_uuid = uuid.UUID(document_id)

    async with async_session_factory() as session:
        doc = await session.get(Document, doc_uuid)
        if doc is None:
            logger.error("ingest: document not found", extra={"document_id": document_id})
            return document_id

        try:
            doc.status = DocumentStatus.PROCESSING

            # 1. Load raw content → LangChain Document list
            lc_docs = await ingestion_service.load_document(doc)

            # 2. PII detection (detect-and-warn; never blocks)
            full_text = "\n".join(d.page_content for d in lc_docs)
            detected, pii_types = pii_service.detect_pii(full_text)
            doc.pii_detected = detected
            doc.pii_types = pii_types or None

            # 3. Chunk + persist Chunk rows inside the same transaction
            chunks = await chunking_service.chunk_and_persist(
                session, doc=doc, lc_docs=lc_docs
            )

            # 4. Embed + upsert into Chroma (sync call offloaded to executor)
            await embedding_service.upsert_chunks(
                user_id=doc.user_id,
                doc_id=doc.id,
                chunks=chunks,
            )

            # 5. Mark ready; update counters
            doc.status = DocumentStatus.READY
            doc.token_count = sum(c.token_count for c in chunks)
            doc.chunk_count = len(chunks)
            await session.commit()

            logger.info(
                "ingest complete",
                extra={
                    "document_id": document_id,
                    "chunks": doc.chunk_count,
                    "tokens": doc.token_count,
                    "pii": doc.pii_detected,
                },
            )

        except Exception as exc:
            await session.rollback()
            failed_doc = await session.get(Document, doc_uuid)
            if failed_doc is not None:
                failed_doc.status = DocumentStatus.FAILED
                failed_doc.error_message = str(exc)[:1000]
                await session.commit()
            logger.exception(
                "ingest_document failed",
                extra={"document_id": document_id, "error": str(exc)},
            )
            raise

    return document_id


@celery_app.task(name="doc_summarizer.workers.tasks.ingest_document")
def ingest_document(document_id: str) -> str:
    """Phase 3: load → PII detect → chunk → embed → mark READY."""
    result = _run_in_worker_loop(_ingest(document_id))
    return result


# ── Summarize pipeline ────────────────────────────────────────────────────────


async def _summarize(summary_id: str) -> str:
    from doc_summarizer.services import summarization_service

    sum_uuid = uuid.UUID(summary_id)

    async with async_session_factory() as session:
        summary = await session.get(Summary, sum_uuid)
        if summary is None:
            logger.error(
                "summarize: summary not found", extra={"summary_id": summary_id}
            )
            return summary_id

        doc = await session.get(Document, summary.document_id)
        if doc is None or doc.status != DocumentStatus.READY:
            summary.status = SummaryStatus.FAILED
            summary.error_message = "Document is not in READY state."
            await session.commit()
            logger.error(
                "summarize: document not ready",
                extra={"summary_id": summary_id, "doc_status": doc.status if doc else None},
            )
            return summary_id

        # Load chunks ordered by ordinal
        chunk_result = await session.execute(
            select(Chunk)
            .where(Chunk.document_id == doc.id)
            .order_by(Chunk.ordinal)
        )
        chunks = list(chunk_result.scalars().all())

        try:
            summary.status = SummaryStatus.RUNNING
            await session.flush()

            update = await summarization_service.run_summary(
                summary=summary, chunks=chunks
            )

            summary.content_md = _sanitize_md(update["content_md"])
            summary.structured = update["structured"]
            summary.token_in = update["token_in"]
            summary.token_out = update["token_out"]
            summary.cost_usd = update["cost_usd"]
            summary.latency_ms = update["latency_ms"]
            summary.routing_decision = update["routing_decision"]
            summary.status = SummaryStatus.COMPLETED
            await session.commit()

            logger.info(
                "summarize complete",
                extra={
                    "summary_id": summary_id,
                    "strategy": update["routing_decision"]["chosen_strategy"],
                    "tokens_in": update["token_in"],
                    "tokens_out": update["token_out"],
                    "cost_usd": update["cost_usd"],
                    "latency_ms": update["latency_ms"],
                },
            )

            # Fire evaluate_summary as a follow-on task (D11: non-blocking)
            evaluate_summary.delay(summary_id)

        except Exception as exc:
            await session.rollback()
            failed_summary = await session.get(Summary, sum_uuid)
            if failed_summary is not None:
                failed_summary.status = SummaryStatus.FAILED
                failed_summary.error_message = str(exc)[:1000]
                await session.commit()
            logger.exception(
                "summarize_document failed",
                extra={"summary_id": summary_id, "error": str(exc)},
            )
            raise

    return summary_id


@celery_app.task(name="doc_summarizer.workers.tasks.summarize_document")
def summarize_document(summary_id: str) -> str:
    """Phase 4: route → chain → persist → mark COMPLETED."""
    return _run_in_worker_loop(_summarize(summary_id))


# ── Evaluate pipeline ─────────────────────────────────────────────────────────


async def _evaluate(summary_id: str) -> str:
    from doc_summarizer.services import eval_service

    sum_uuid = uuid.UUID(summary_id)

    async with async_session_factory() as session:
        async with session.begin():
            summary = await session.get(Summary, sum_uuid)
            if summary is None or summary.status != SummaryStatus.COMPLETED:
                return summary_id

            chunk_result = await session.execute(
                select(Chunk)
                .where(Chunk.document_id == summary.document_id)
                .order_by(Chunk.ordinal)
            )
            chunks = list(chunk_result.scalars().all())

            try:
                scores = await eval_service.evaluate(summary=summary, chunks=chunks)

                eval_row = Eval(
                    summary_id=summary.id,
                    faithfulness=scores["faithfulness"],
                    relevance=scores["relevance"],
                    coherence=scores["coherence"],
                    flagged=scores["flagged"],
                    judge_model=scores["judge_model"],
                    judge_notes=scores["judge_notes"],
                )
                session.add(eval_row)

                logger.info(
                    "evaluate complete",
                    extra={
                        "summary_id": summary_id,
                        "faithfulness": scores["faithfulness"],
                        "flagged": scores["flagged"],
                    },
                )

            except Exception as exc:
                # D11: eval failure is non-blocking — log and continue
                logger.exception(
                    "evaluate_summary failed (non-blocking)",
                    extra={"summary_id": summary_id, "error": str(exc)},
                )

    return summary_id


@celery_app.task(name="doc_summarizer.workers.tasks.evaluate_summary")
def evaluate_summary(summary_id: str) -> str:
    """Phase 4: faithfulness LLM-as-judge → evals row (non-blocking, D11)."""
    return _run_in_worker_loop(_evaluate(summary_id))
