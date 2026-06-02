"""Chunking service — split LangChain Documents, count tokens, persist Chunk rows.

chunk_size / chunk_overlap are deliberately conservative: 1000 / 200 chars.
Token counts use cl100k_base (the tiktoken encoding for gpt-4o family).
"""

from __future__ import annotations

from collections.abc import Sequence

import tiktoken
from langchain_core.documents import Document as LCDocument
from langchain_text_splitters import RecursiveCharacterTextSplitter
from sqlalchemy.ext.asyncio import AsyncSession

from doc_summarizer.config import get_settings
from doc_summarizer.db.models import Chunk, Document as OrmDocument

_CHUNK_SIZE = 1000
_CHUNK_OVERLAP = 200
_TIKTOKEN_ENCODING = "cl100k_base"


def _get_encoder() -> tiktoken.Encoding:
    return tiktoken.get_encoding(_TIKTOKEN_ENCODING)


async def chunk_and_persist(
    session: AsyncSession,
    *,
    doc: OrmDocument,
    lc_docs: Sequence[LCDocument],
) -> list[Chunk]:
    """Split *lc_docs*, count tokens, write Chunk rows, return them (IDs already set)."""
    settings = get_settings()
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=_CHUNK_SIZE,
        chunk_overlap=_CHUNK_OVERLAP,
        separators=["\n\n", "\n", " ", ""],
    )
    splits = splitter.split_documents(list(lc_docs))

    if len(splits) > settings.max_chunks_per_doc:
        raise ValueError(
            f"Document produces {len(splits)} chunks which exceeds the limit of "
            f"{settings.max_chunks_per_doc}. Use a smaller document."
        )

    enc = _get_encoder()
    chunks: list[Chunk] = []
    for ordinal, split in enumerate(splits):
        token_count = len(enc.encode(split.page_content))
        chunks.append(
            Chunk(
                document_id=doc.id,
                user_id=doc.user_id,
                ordinal=ordinal,
                text=split.page_content,
                token_count=token_count,
                chunk_metadata=split.metadata or {},
            )
        )

    if chunks:
        session.add_all(chunks)
        await session.flush()

    return chunks
