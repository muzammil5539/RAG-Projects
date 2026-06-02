"""Unit tests for document_service — DB session and Celery task are mocked."""

from __future__ import annotations

import hashlib
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException

from doc_summarizer.db.models import Document, DocumentStatus, SourceType
from doc_summarizer.services import document_service


def _make_session() -> MagicMock:
    session = MagicMock()
    session.flush = AsyncMock()
    session.refresh = AsyncMock()
    return session


def _make_doc(**overrides) -> Document:
    base = dict(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        organization_id=None,
        title="test.txt",
        source_type=SourceType.UPLOAD,
        mime_type="text/plain",
        byte_size=5,
        raw_bytes=b"hello",
        checksum=hashlib.sha256(b"hello").hexdigest(),
        status=DocumentStatus.PENDING,
        pii_detected=False,
    )
    base.update(overrides)
    return Document(**base)


@pytest.mark.unit
class TestUploadDocument:
    @pytest.fixture(autouse=True)
    def _patch_task(self):
        with patch("doc_summarizer.services.document_service.worker_tasks") as m:
            m.ingest_document = MagicMock()
            m.ingest_document.delay = MagicMock()
            self.mock_tasks = m
            yield

    async def test_rejects_file_exceeding_50mb(self):
        session = _make_session()
        big = b"x" * (52_428_801)
        with pytest.raises(HTTPException) as exc:
            await document_service.upload_document(
                session=session,
                user_id=uuid.uuid4(),
                organization_id=None,
                filename="big.pdf",
                mime_type="application/pdf",
                data=big,
            )
        assert exc.value.status_code == 413

    async def test_rejects_disallowed_mime_type(self):
        session = _make_session()
        with pytest.raises(HTTPException) as exc:
            await document_service.upload_document(
                session=session,
                user_id=uuid.uuid4(),
                organization_id=None,
                filename="photo.png",
                mime_type="image/png",
                data=b"fake-png",
            )
        assert exc.value.status_code == 415

    async def test_dedup_returns_existing_without_enqueue(self):
        session = _make_session()
        content = b"duplicate content"
        existing = _make_doc(checksum=hashlib.sha256(content).hexdigest())
        with patch("doc_summarizer.services.document_service.DocumentRepository") as R:
            R.return_value.get_by_checksum = AsyncMock(return_value=existing)
            result = await document_service.upload_document(
                session=session,
                user_id=uuid.uuid4(),
                organization_id=None,
                filename="dup.txt",
                mime_type="text/plain",
                data=content,
            )
        assert result is existing
        self.mock_tasks.ingest_document.delay.assert_not_called()

    async def test_new_document_persisted_and_enqueued(self):
        session = _make_session()
        content = b"brand new document"
        created = _make_doc(checksum=hashlib.sha256(content).hexdigest())
        with patch("doc_summarizer.services.document_service.DocumentRepository") as R:
            R.return_value.get_by_checksum = AsyncMock(return_value=None)
            R.return_value.create = AsyncMock(return_value=created)
            result = await document_service.upload_document(
                session=session,
                user_id=uuid.uuid4(),
                organization_id=None,
                filename="new.txt",
                mime_type="text/plain",
                data=content,
            )
        assert result is created
        self.mock_tasks.ingest_document.delay.assert_called_once_with(str(created.id))

    async def test_checksum_is_sha256_of_content(self):
        session = _make_session()
        content = b"checksum test"
        expected = hashlib.sha256(content).hexdigest()
        captured = {}
        with patch("doc_summarizer.services.document_service.DocumentRepository") as R:
            R.return_value.get_by_checksum = AsyncMock(return_value=None)

            async def _capture_create(doc):
                captured["checksum"] = doc.checksum
                return doc

            R.return_value.create = _capture_create
            await document_service.upload_document(
                session=session,
                user_id=uuid.uuid4(),
                organization_id=None,
                filename="ck.txt",
                mime_type="text/plain",
                data=content,
            )
        assert captured["checksum"] == expected

    async def test_allowed_mime_types_all_accepted(self):
        allowed = [
            ("application/pdf", b"%PDF fake"),
            ("text/plain", b"plain text"),
            ("text/markdown", b"# heading"),
            ("text/html", b"<html></html>"),
        ]
        for mime, data in allowed:
            session = _make_session()
            created = _make_doc(mime_type=mime)
            with patch("doc_summarizer.services.document_service.DocumentRepository") as R:
                R.return_value.get_by_checksum = AsyncMock(return_value=None)
                R.return_value.create = AsyncMock(return_value=created)
                result = await document_service.upload_document(
                    session=session,
                    user_id=uuid.uuid4(),
                    organization_id=None,
                    filename="file",
                    mime_type=mime,
                    data=data,
                )
            assert result is created, f"MIME {mime} should be accepted"


@pytest.mark.unit
class TestIngestUrlDocument:
    @pytest.fixture(autouse=True)
    def _patch_task(self):
        with patch("doc_summarizer.services.document_service.worker_tasks") as m:
            m.ingest_document = MagicMock()
            m.ingest_document.delay = MagicMock()
            self.mock_tasks = m
            yield

    async def test_url_dedup_returns_existing(self):
        session = _make_session()
        url = "https://example.com/doc.pdf"
        checksum = hashlib.sha256(url.encode()).hexdigest()
        existing = _make_doc(checksum=checksum, source_type=SourceType.URL)
        with patch("doc_summarizer.services.document_service.DocumentRepository") as R:
            R.return_value.get_by_checksum = AsyncMock(return_value=existing)
            result = await document_service.ingest_url_document(
                session=session,
                user_id=uuid.uuid4(),
                organization_id=None,
                url=url,
                title=None,
            )
        assert result is existing
        self.mock_tasks.ingest_document.delay.assert_not_called()

    async def test_new_url_enqueues_ingest(self):
        session = _make_session()
        url = "https://example.com/new.pdf"
        created = _make_doc(source_type=SourceType.URL)
        with patch("doc_summarizer.services.document_service.DocumentRepository") as R:
            R.return_value.get_by_checksum = AsyncMock(return_value=None)
            R.return_value.create = AsyncMock(return_value=created)
            result = await document_service.ingest_url_document(
                session=session,
                user_id=uuid.uuid4(),
                organization_id=None,
                url=url,
                title="My Doc",
            )
        assert result is created
        self.mock_tasks.ingest_document.delay.assert_called_once_with(str(created.id))
