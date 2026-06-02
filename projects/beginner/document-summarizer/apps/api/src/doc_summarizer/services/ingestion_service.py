"""Ingestion service — raw bytes / URL → list of LangChain Documents.

Each loader returns a list so multi-page formats (PDF) preserve page metadata.
The caller is responsible for error handling; this module raises on failure.
"""

from __future__ import annotations

import io
from typing import TYPE_CHECKING

import httpx
from langchain_core.documents import Document as LCDocument

from doc_summarizer.db.models import Document as OrmDocument, SourceType

if TYPE_CHECKING:
    pass


async def load_document(doc: OrmDocument) -> list[LCDocument]:
    """Entry point: dispatch to the right loader based on source_type."""
    if doc.source_type == SourceType.UPLOAD:
        if not doc.raw_bytes:
            return [LCDocument(page_content="[empty upload]", metadata={"document_id": str(doc.id)})]
        return _load_from_bytes(doc.raw_bytes, doc.mime_type, str(doc.id))
    return await _load_from_url(str(doc.source_url), str(doc.id))


# ── Byte-based loaders ────────────────────────────────────────────────────────

def _load_from_bytes(data: bytes, mime_type: str, doc_id: str) -> list[LCDocument]:
    meta = {"document_id": doc_id, "source": "upload"}
    if mime_type == "application/pdf":
        return _load_pdf(data, meta)
    if mime_type in (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/msword",
    ):
        return _load_docx(data, meta)
    if mime_type == "text/html":
        return _load_html(data.decode("utf-8", errors="replace"), meta)
    # text/plain, text/markdown, or any unknown text type
    text = data.decode("utf-8", errors="replace")
    return [LCDocument(page_content=text, metadata={**meta, "page": 0})]


def _load_pdf(data: bytes, meta: dict) -> list[LCDocument]:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    docs: list[LCDocument] = []
    for i, page in enumerate(reader.pages):
        text = page.extract_text() or ""
        if text.strip():
            docs.append(LCDocument(page_content=text, metadata={**meta, "page": i}))
    # Guard: never return empty list downstream
    return docs or [LCDocument(page_content="[no extractable text]", metadata={**meta, "page": 0})]


def _load_docx(data: bytes, meta: dict) -> list[LCDocument]:
    try:
        import docx2txt

        text = docx2txt.process(io.BytesIO(data))
    except Exception:
        from docx import Document as DocxDoc

        doc = DocxDoc(io.BytesIO(data))
        text = "\n".join(p.text for p in doc.paragraphs if p.text.strip())
    return [LCDocument(page_content=text or "[empty document]", metadata={**meta, "page": 0})]


def _load_html(html: str, meta: dict) -> list[LCDocument]:
    import html2text

    h = html2text.HTML2Text()
    h.ignore_links = False
    h.body_width = 0  # no wrapping
    text = h.handle(html)
    return [LCDocument(page_content=text, metadata={**meta, "page": 0})]


# ── URL loader ────────────────────────────────────────────────────────────────

async def _load_from_url(url: str, doc_id: str) -> list[LCDocument]:
    meta = {"document_id": doc_id, "source": url}
    async with httpx.AsyncClient(
        timeout=30.0,
        follow_redirects=True,
        headers={"User-Agent": "DocSummarizer/1.0"},
    ) as client:
        resp = await client.get(url)
        resp.raise_for_status()

    content_type = resp.headers.get("content-type", "text/html").lower()
    if "pdf" in content_type:
        return _load_pdf(resp.content, meta)
    if "plain" in content_type or "markdown" in content_type:
        return [LCDocument(page_content=resp.text, metadata={**meta, "page": 0})]
    return _load_html(resp.text, meta)
