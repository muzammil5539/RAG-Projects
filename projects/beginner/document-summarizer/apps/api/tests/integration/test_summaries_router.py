"""Integration tests for the summaries router."""

from __future__ import annotations

import io

import pytest
from httpx import AsyncClient

_TXT_BYTES = b"Summary test document with enough text to summarize properly."


async def _upload(client: AsyncClient, headers: dict) -> str:
    """Helper: upload a text file and return its doc_id."""
    resp = await client.post(
        "/api/v1/documents",
        files={"file": ("summary_doc.txt", io.BytesIO(_TXT_BYTES), "text/plain")},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


@pytest.mark.integration
class TestCreateSummary:
    async def test_create_summary_returns_pending(
        self, client: AsyncClient, auth_headers: dict
    ):
        doc_id = await _upload(client, auth_headers)
        resp = await client.post(
            f"/api/v1/documents/{doc_id}/summaries",
            json={"strategy": "auto", "length": "medium"},
            headers=auth_headers,
        )
        assert resp.status_code == 201
        body = resp.json()
        assert body["status"] == "pending"
        assert body["document_id"] == doc_id
        assert body["strategy"] == "auto"
        assert body["length"] == "medium"
        assert "id" in body

    async def test_create_summary_uses_correct_models(
        self, client: AsyncClient, auth_headers: dict
    ):
        doc_id = await _upload(client, auth_headers)
        resp = await client.post(
            f"/api/v1/documents/{doc_id}/summaries",
            json={"strategy": "map_reduce", "length": "short"},
            headers=auth_headers,
        )
        assert resp.status_code == 201
        body = resp.json()
        assert body["model_primary"] == "gpt-4o-mini"
        assert body["model_final"] == "gpt-4o"

    async def test_create_summary_custom_model_override(
        self, client: AsyncClient, auth_headers: dict
    ):
        doc_id = await _upload(client, auth_headers)
        resp = await client.post(
            f"/api/v1/documents/{doc_id}/summaries",
            json={"strategy": "stuff", "length": "long", "model": "gpt-4o"},
            headers=auth_headers,
        )
        assert resp.status_code == 201
        assert resp.json()["model_primary"] == "gpt-4o"

    async def test_create_summary_nonexistent_doc_returns_404(
        self, client: AsyncClient, auth_headers: dict
    ):
        resp = await client.post(
            "/api/v1/documents/00000000-0000-0000-0000-000000000000/summaries",
            json={"strategy": "auto", "length": "medium"},
            headers=auth_headers,
        )
        assert resp.status_code == 404

    async def test_create_summary_dispatches_celery_task(
        self, client: AsyncClient, auth_headers: dict, _mock_celery: dict
    ):
        doc_id = await _upload(client, auth_headers)
        resp = await client.post(
            f"/api/v1/documents/{doc_id}/summaries",
            json={"strategy": "auto", "length": "medium"},
            headers=auth_headers,
        )
        assert resp.status_code == 201
        _mock_celery["summarize"].delay.assert_called_once_with(resp.json()["id"])

    async def test_create_summary_unauthenticated_returns_401(
        self, client: AsyncClient
    ):
        resp = await client.post(
            "/api/v1/documents/00000000-0000-0000-0000-000000000000/summaries",
            json={"strategy": "auto", "length": "medium"},
        )
        assert resp.status_code == 401


@pytest.mark.integration
class TestGetSummary:
    async def test_get_existing_summary(
        self, client: AsyncClient, auth_headers: dict
    ):
        doc_id = await _upload(client, auth_headers)
        create = await client.post(
            f"/api/v1/documents/{doc_id}/summaries",
            json={"strategy": "auto", "length": "medium"},
            headers=auth_headers,
        )
        summary_id = create.json()["id"]
        resp = await client.get(
            f"/api/v1/documents/{doc_id}/summaries/{summary_id}",
            headers=auth_headers,
        )
        assert resp.status_code == 200
        assert resp.json()["id"] == summary_id

    async def test_get_nonexistent_summary_returns_404(
        self, client: AsyncClient, auth_headers: dict
    ):
        doc_id = await _upload(client, auth_headers)
        resp = await client.get(
            f"/api/v1/documents/{doc_id}/summaries/00000000-0000-0000-0000-000000000000",
            headers=auth_headers,
        )
        assert resp.status_code == 404

    async def test_get_summary_wrong_doc_returns_404(
        self, client: AsyncClient, auth_headers: dict
    ):
        """Summary exists but belongs to a different doc — must return 404."""
        doc1_id = await _upload(client, auth_headers)
        doc2_id = await _upload(client, auth_headers)
        create = await client.post(
            f"/api/v1/documents/{doc1_id}/summaries",
            json={"strategy": "auto", "length": "medium"},
            headers=auth_headers,
        )
        summary_id = create.json()["id"]
        resp = await client.get(
            f"/api/v1/documents/{doc2_id}/summaries/{summary_id}",
            headers=auth_headers,
        )
        assert resp.status_code == 404


@pytest.mark.integration
class TestStreamSummary:
    async def test_stream_returns_sse_content_type(
        self, client: AsyncClient, auth_headers: dict
    ):
        doc_id = await _upload(client, auth_headers)
        create = await client.post(
            f"/api/v1/documents/{doc_id}/summaries",
            json={"strategy": "auto", "length": "medium"},
            headers=auth_headers,
        )
        summary_id = create.json()["id"]
        resp = await client.get(
            f"/api/v1/documents/{doc_id}/summaries/{summary_id}/stream",
            headers=auth_headers,
        )
        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers["content-type"]
        assert "data:" in resp.text

    async def test_stream_nonexistent_summary_returns_404(
        self, client: AsyncClient, auth_headers: dict
    ):
        doc_id = await _upload(client, auth_headers)
        resp = await client.get(
            f"/api/v1/documents/{doc_id}/summaries/00000000-0000-0000-0000-000000000000/stream",
            headers=auth_headers,
        )
        assert resp.status_code == 404
