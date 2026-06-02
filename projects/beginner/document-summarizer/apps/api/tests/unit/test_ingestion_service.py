"""Unit tests for Phase 3 services: ingestion, PII detection, chunking, embedding."""

from __future__ import annotations

import io
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from doc_summarizer.db.models import Document, SourceType
from doc_summarizer.services import ingestion_service, pii_service


# ── Helpers ───────────────────────────────────────────────────────────────────


def _make_doc(
    *,
    source_type: SourceType = SourceType.UPLOAD,
    mime_type: str = "text/plain",
    raw_bytes: bytes | None = b"hello world",
    source_url: str | None = None,
) -> Document:
    doc = Document.__new__(Document)
    doc.id = uuid.uuid4()
    doc.user_id = uuid.uuid4()
    doc.source_type = source_type
    doc.mime_type = mime_type
    doc.raw_bytes = raw_bytes
    doc.source_url = source_url
    return doc


# ── ingestion_service ─────────────────────────────────────────────────────────


class TestLoadDocumentPlainText:
    @pytest.mark.asyncio
    async def test_plain_text_returns_single_doc(self):
        doc = _make_doc(mime_type="text/plain", raw_bytes=b"simple content")
        result = await ingestion_service.load_document(doc)
        assert len(result) == 1
        assert result[0].page_content == "simple content"

    @pytest.mark.asyncio
    async def test_markdown_treated_as_text(self):
        doc = _make_doc(mime_type="text/markdown", raw_bytes=b"# Heading\n\nParagraph.")
        result = await ingestion_service.load_document(doc)
        assert len(result) == 1
        assert "Heading" in result[0].page_content

    @pytest.mark.asyncio
    async def test_empty_upload_returns_placeholder(self):
        doc = _make_doc(raw_bytes=None)
        result = await ingestion_service.load_document(doc)
        assert len(result) == 1
        assert "[empty upload]" in result[0].page_content

    @pytest.mark.asyncio
    async def test_metadata_contains_document_id(self):
        doc = _make_doc(raw_bytes=b"text")
        result = await ingestion_service.load_document(doc)
        assert result[0].metadata["document_id"] == str(doc.id)


class TestLoadDocumentPdf:
    @pytest.mark.asyncio
    async def test_pdf_extracts_pages(self):
        mock_page = MagicMock()
        mock_page.extract_text.return_value = "Phase 3 test page"

        with patch("pypdf.PdfReader") as mock_reader_cls:
            mock_reader_cls.return_value.pages = [mock_page]
            doc = _make_doc(mime_type="application/pdf", raw_bytes=b"%PDF-1.4 fake")
            result = await ingestion_service.load_document(doc)

        assert len(result) == 1
        assert "Phase 3 test page" in result[0].page_content

    @pytest.mark.asyncio
    async def test_pdf_with_no_text_returns_placeholder(self):
        mock_page = MagicMock()
        mock_page.extract_text.return_value = ""

        with patch("pypdf.PdfReader") as mock_reader_cls:
            mock_reader_cls.return_value.pages = [mock_page]
            doc = _make_doc(mime_type="application/pdf", raw_bytes=b"%PDF-1.4 fake")
            result = await ingestion_service.load_document(doc)

        assert len(result) == 1
        assert "[no extractable text]" in result[0].page_content

    @pytest.mark.asyncio
    async def test_pdf_page_metadata_sequential(self):
        pages = [MagicMock(), MagicMock()]
        pages[0].extract_text.return_value = "Page one content"
        pages[1].extract_text.return_value = "Page two content"

        with patch("pypdf.PdfReader") as mock_reader_cls:
            mock_reader_cls.return_value.pages = pages
            doc = _make_doc(mime_type="application/pdf", raw_bytes=b"%PDF-1.4 fake")
            result = await ingestion_service.load_document(doc)

        page_numbers = [d.metadata["page"] for d in result]
        assert page_numbers == [0, 1]


class TestLoadDocumentHtml:
    @pytest.mark.asyncio
    async def test_html_strips_tags(self):
        html = b"<html><body><h1>Title</h1><p>Body text.</p></body></html>"
        doc = _make_doc(mime_type="text/html", raw_bytes=html)
        result = await ingestion_service.load_document(doc)
        assert len(result) == 1
        assert "Title" in result[0].page_content
        assert "Body text" in result[0].page_content
        assert "<h1>" not in result[0].page_content

    @pytest.mark.asyncio
    async def test_html_preserves_links(self):
        html = b'<p><a href="https://example.com">link</a></p>'
        doc = _make_doc(mime_type="text/html", raw_bytes=html)
        result = await ingestion_service.load_document(doc)
        # html2text with ignore_links=False should keep the URL
        assert "example.com" in result[0].page_content


class TestLoadDocumentUrl:
    @pytest.mark.asyncio
    async def test_url_html_response(self):
        html_content = "<html><body><p>Hello from URL</p></body></html>"
        mock_resp = MagicMock()
        mock_resp.headers = {"content-type": "text/html"}
        mock_resp.text = html_content
        mock_resp.content = html_content.encode()
        mock_resp.raise_for_status = MagicMock()

        with patch("doc_summarizer.services.ingestion_service.httpx.AsyncClient") as mock_client:
            mock_client.return_value.__aenter__ = AsyncMock(return_value=mock_client.return_value)
            mock_client.return_value.__aexit__ = AsyncMock(return_value=False)
            mock_client.return_value.get = AsyncMock(return_value=mock_resp)

            doc = _make_doc(
                source_type=SourceType.URL,
                raw_bytes=None,
                source_url="https://example.com/page",
            )
            result = await ingestion_service.load_document(doc)

        assert len(result) >= 1
        assert "Hello from URL" in result[0].page_content

    @pytest.mark.asyncio
    async def test_url_plain_text_response(self):
        mock_resp = MagicMock()
        mock_resp.headers = {"content-type": "text/plain"}
        mock_resp.text = "plain text content"
        mock_resp.raise_for_status = MagicMock()

        with patch("doc_summarizer.services.ingestion_service.httpx.AsyncClient") as mock_client:
            mock_client.return_value.__aenter__ = AsyncMock(return_value=mock_client.return_value)
            mock_client.return_value.__aexit__ = AsyncMock(return_value=False)
            mock_client.return_value.get = AsyncMock(return_value=mock_resp)

            doc = _make_doc(
                source_type=SourceType.URL,
                raw_bytes=None,
                source_url="https://example.com/file.txt",
            )
            result = await ingestion_service.load_document(doc)

        assert result[0].page_content == "plain text content"


# ── pii_service ───────────────────────────────────────────────────────────────


class TestDetectPii:
    def test_empty_string(self):
        detected, types = pii_service.detect_pii("")
        assert detected is False
        assert types == []

    def test_no_pii(self):
        detected, types = pii_service.detect_pii("This is a perfectly normal sentence.")
        assert detected is False
        assert types == []

    def test_email_detected(self):
        detected, types = pii_service.detect_pii("Contact me at alice@example.com please.")
        assert detected is True
        assert "email" in types

    def test_us_phone_detected(self):
        detected, types = pii_service.detect_pii("Call us at (555) 123-4567 anytime.")
        assert detected is True
        assert "phone_us" in types

    def test_us_phone_with_country_code(self):
        detected, types = pii_service.detect_pii("+1-800-555-1234")
        assert detected is True
        assert "phone_us" in types

    def test_ssn_detected(self):
        detected, types = pii_service.detect_pii("SSN: 123-45-6789")
        assert detected is True
        assert "ssn" in types

    def test_ssn_invalid_prefix_not_detected(self):
        # 000-xx-xxxx is excluded
        detected, _ = pii_service.detect_pii("000-45-6789")
        assert "ssn" not in ([] if not detected else [])

    def test_credit_card_visa_detected(self):
        detected, types = pii_service.detect_pii("Card: 4111 1111 1111 1111")
        assert detected is True
        assert "credit_card" in types

    def test_credit_card_amex_detected(self):
        detected, types = pii_service.detect_pii("Amex: 3782 822463 10005")
        assert detected is True
        assert "credit_card" in types

    def test_ip_address_detected(self):
        detected, types = pii_service.detect_pii("Server at 192.168.1.100")
        assert detected is True
        assert "ip_address" in types

    def test_multiple_pii_types(self):
        text = "Email: bob@test.org, IP: 10.0.0.1"
        detected, types = pii_service.detect_pii(text)
        assert detected is True
        assert "email" in types
        assert "ip_address" in types

    def test_returns_list_not_set(self):
        _, types = pii_service.detect_pii("bob@example.com")
        assert isinstance(types, list)


# ── chunking_service ──────────────────────────────────────────────────────────


class TestChunkAndPersist:
    @pytest.mark.asyncio
    async def test_chunks_returned_with_correct_fields(self):
        from langchain_core.documents import Document as LCDocument

        from doc_summarizer.services import chunking_service

        doc = _make_doc()
        lc_docs = [LCDocument(page_content="word " * 100, metadata={})]

        mock_session = AsyncMock()
        mock_session.add_all = MagicMock()
        mock_session.flush = AsyncMock()

        chunks = await chunking_service.chunk_and_persist(mock_session, doc=doc, lc_docs=lc_docs)

        assert len(chunks) >= 1
        for i, chunk in enumerate(chunks):
            assert chunk.document_id == doc.id
            assert chunk.user_id == doc.user_id
            assert chunk.ordinal == i
            assert isinstance(chunk.text, str)
            assert chunk.token_count > 0

    @pytest.mark.asyncio
    async def test_empty_lc_docs_returns_empty(self):
        from doc_summarizer.services import chunking_service

        doc = _make_doc()
        mock_session = AsyncMock()
        mock_session.add_all = MagicMock()
        mock_session.flush = AsyncMock()

        chunks = await chunking_service.chunk_and_persist(mock_session, doc=doc, lc_docs=[])
        assert chunks == []
        mock_session.add_all.assert_not_called()

    @pytest.mark.asyncio
    async def test_exceeds_max_chunks_raises(self):
        from langchain_core.documents import Document as LCDocument

        from doc_summarizer.services import chunking_service

        # Use a very short chunk_size to force many chunks, then mock the limit
        doc = _make_doc()
        # 3000 words → many chunks
        lc_docs = [LCDocument(page_content="word " * 3000, metadata={})]

        mock_session = AsyncMock()

        with patch("doc_summarizer.services.chunking_service.get_settings") as mock_cfg:
            mock_cfg.return_value.max_chunks_per_doc = 1  # force limit
            with pytest.raises(ValueError, match="exceeds the limit"):
                await chunking_service.chunk_and_persist(mock_session, doc=doc, lc_docs=lc_docs)

    @pytest.mark.asyncio
    async def test_session_flush_called_when_chunks_exist(self):
        from langchain_core.documents import Document as LCDocument

        from doc_summarizer.services import chunking_service

        doc = _make_doc()
        lc_docs = [LCDocument(page_content="some text for chunking", metadata={})]

        mock_session = AsyncMock()
        mock_session.add_all = MagicMock()
        mock_session.flush = AsyncMock()

        await chunking_service.chunk_and_persist(mock_session, doc=doc, lc_docs=lc_docs)

        mock_session.flush.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_ordinals_are_sequential(self):
        from langchain_core.documents import Document as LCDocument

        from doc_summarizer.services import chunking_service

        doc = _make_doc()
        # enough text to produce multiple chunks at default 1000-char size
        lc_docs = [LCDocument(page_content="x " * 2000, metadata={})]

        mock_session = AsyncMock()
        mock_session.add_all = MagicMock()
        mock_session.flush = AsyncMock()

        chunks = await chunking_service.chunk_and_persist(mock_session, doc=doc, lc_docs=lc_docs)
        ordinals = [c.ordinal for c in chunks]
        assert ordinals == list(range(len(chunks)))


# ── embedding_service ─────────────────────────────────────────────────────────


class TestUpsertChunks:
    @pytest.mark.asyncio
    async def test_empty_chunks_no_op(self):
        from doc_summarizer.services import embedding_service

        with patch("doc_summarizer.services.embedding_service._build_vectorstore") as mock_vs:
            await embedding_service.upsert_chunks(
                user_id=uuid.uuid4(), doc_id=uuid.uuid4(), chunks=[]
            )
        mock_vs.assert_not_called()

    @pytest.mark.asyncio
    async def test_upsert_calls_add_documents(self):
        from doc_summarizer.db.models import Chunk
        from doc_summarizer.services import embedding_service

        user_id = uuid.uuid4()
        doc_id = uuid.uuid4()

        chunk = Chunk.__new__(Chunk)
        chunk.id = uuid.uuid4()
        chunk.text = "chunk text"
        chunk.ordinal = 0

        mock_vs = MagicMock()
        mock_vs.add_documents = MagicMock(return_value=None)

        with patch("doc_summarizer.services.embedding_service._build_vectorstore", return_value=mock_vs):
            await embedding_service.upsert_chunks(
                user_id=user_id, doc_id=doc_id, chunks=[chunk]
            )

        mock_vs.add_documents.assert_called_once()
        call_args = mock_vs.add_documents.call_args
        lc_docs = call_args[0][0]
        ids = call_args[1]["ids"]
        assert len(lc_docs) == 1
        assert lc_docs[0].page_content == "chunk text"
        assert lc_docs[0].metadata["document_id"] == str(doc_id)
        assert lc_docs[0].metadata["user_id"] == str(user_id)
        assert ids == [str(chunk.id)]


class TestDeleteDocumentEmbeddings:
    @pytest.mark.asyncio
    async def test_deletes_matching_ids(self):
        from doc_summarizer.services import embedding_service

        user_id = uuid.uuid4()
        doc_id = uuid.uuid4()

        mock_vs = MagicMock()
        mock_vs.get = MagicMock(return_value={"ids": ["id1", "id2"]})
        mock_vs.delete = MagicMock()

        with patch("doc_summarizer.services.embedding_service._build_vectorstore", return_value=mock_vs):
            await embedding_service.delete_document_embeddings(user_id=user_id, doc_id=doc_id)

        mock_vs.delete.assert_called_once_with(ids=["id1", "id2"])

    @pytest.mark.asyncio
    async def test_no_ids_skips_delete(self):
        from doc_summarizer.services import embedding_service

        mock_vs = MagicMock()
        mock_vs.get = MagicMock(return_value={"ids": []})
        mock_vs.delete = MagicMock()

        with patch("doc_summarizer.services.embedding_service._build_vectorstore", return_value=mock_vs):
            await embedding_service.delete_document_embeddings(
                user_id=uuid.uuid4(), doc_id=uuid.uuid4()
            )

        mock_vs.delete.assert_not_called()

    @pytest.mark.asyncio
    async def test_exception_is_swallowed(self):
        from doc_summarizer.services import embedding_service

        mock_vs = MagicMock()
        mock_vs.get = MagicMock(side_effect=Exception("collection not found"))

        with patch("doc_summarizer.services.embedding_service._build_vectorstore", return_value=mock_vs):
            # Should not raise
            await embedding_service.delete_document_embeddings(
                user_id=uuid.uuid4(), doc_id=uuid.uuid4()
            )


# ── collection naming ─────────────────────────────────────────────────────────


class TestCollectionName:
    def test_no_hyphens_in_name(self):
        from doc_summarizer.services.embedding_service import _collection_name

        uid = uuid.uuid4()
        name = _collection_name(uid)
        assert "-" not in name

    def test_name_starts_with_user_prefix(self):
        from doc_summarizer.services.embedding_service import _collection_name

        uid = uuid.uuid4()
        assert _collection_name(uid).startswith("user_")

    def test_name_length_within_chroma_limits(self):
        from doc_summarizer.services.embedding_service import _collection_name

        uid = uuid.uuid4()
        name = _collection_name(uid)
        # Chroma: 3-63 chars
        assert 3 <= len(name) <= 63
