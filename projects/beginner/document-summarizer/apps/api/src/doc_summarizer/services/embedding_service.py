"""Embedding service — OpenAI embeddings + ChromaDB upsert/delete.

Uses a per-user Chroma collection (``user_{user_id}``) so that retrieval
in Phase 4 can filter without cross-user leakage (defence-in-depth).

All Chroma calls are synchronous; they are offloaded to a thread-pool
executor so the async event loop is never blocked.
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Sequence

import chromadb
from langchain_chroma import Chroma
from langchain_core.documents import Document as LCDocument
from langchain_openai import OpenAIEmbeddings

from doc_summarizer.config import get_settings
from doc_summarizer.db.models import Chunk


def _collection_name(user_id: uuid.UUID) -> str:
    # Chroma collection names must be 3-63 chars, alphanumeric + underscores/hyphens
    return f"user_{user_id.hex}"


def _build_vectorstore(user_id: uuid.UUID) -> Chroma:
    settings = get_settings()
    client = chromadb.HttpClient(host=settings.chroma_host, port=settings.chroma_port)
    embeddings = OpenAIEmbeddings(
        model=settings.default_embedding_model,
        api_key=settings.openai_api_key,
    )
    return Chroma(
        collection_name=_collection_name(user_id),
        embedding_function=embeddings,
        client=client,
    )


async def upsert_chunks(
    *,
    user_id: uuid.UUID,
    doc_id: uuid.UUID,
    chunks: Sequence[Chunk],
) -> None:
    """Embed *chunks* and upsert into the user's Chroma collection."""
    if not chunks:
        return

    vs = _build_vectorstore(user_id)
    lc_docs = [
        LCDocument(
            page_content=c.text,
            metadata={
                "chunk_id": str(c.id),
                "document_id": str(doc_id),
                "user_id": str(user_id),
                "ordinal": c.ordinal,
            },
        )
        for c in chunks
    ]
    ids = [str(c.id) for c in chunks]

    loop = asyncio.get_event_loop()
    await loop.run_in_executor(None, lambda: vs.add_documents(lc_docs, ids=ids))


async def delete_document_embeddings(*, user_id: uuid.UUID, doc_id: uuid.UUID) -> None:
    """Remove all embeddings for *doc_id* from the user's Chroma collection.

    Called when a document is hard-deleted so orphaned vectors are cleaned up.
    Silently no-ops if the collection or document vectors don't exist yet.
    """
    vs = _build_vectorstore(user_id)

    def _delete_sync() -> None:
        try:
            results = vs.get(where={"document_id": str(doc_id)})
            ids = results.get("ids") or []
            if ids:
                vs.delete(ids=ids)
        except Exception:
            # Collection may not exist yet if ingestion never ran — that's fine
            pass

    loop = asyncio.get_event_loop()
    await loop.run_in_executor(None, _delete_sync)
