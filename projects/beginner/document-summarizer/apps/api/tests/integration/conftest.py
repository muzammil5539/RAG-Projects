"""Integration conftest — patches Celery task dispatch for all integration tests."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest


@pytest.fixture(autouse=True)
def _mock_celery():
    """Prevent ingest_document / summarize_document from hitting a real broker."""
    with (
        patch("doc_summarizer.services.document_service.worker_tasks") as m_doc,
        patch("doc_summarizer.routers.summaries.worker_tasks") as m_sum,
    ):
        m_doc.ingest_document = MagicMock()
        m_doc.ingest_document.delay = MagicMock()
        m_sum.summarize_document = MagicMock()
        m_sum.summarize_document.delay = MagicMock()
        yield {"ingest": m_doc.ingest_document, "summarize": m_sum.summarize_document}
