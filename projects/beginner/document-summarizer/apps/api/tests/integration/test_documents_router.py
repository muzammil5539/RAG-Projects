"""Integration tests for the documents router."""

from __future__ import annotations

import io

import pytest
from httpx import AsyncClient

_PDF_BYTES = b"%PDF-1.4 fake-pdf-content-for-testing"
_TXT_BYTES = b"Hello, this is a plain text document for testing purposes."


def _txt_upload(filename: str = "test.txt", content: bytes = _TXT_BYTES):
    return {"file": (filename, io.BytesIO(content), "text/plain")}


def _pdf_upload(filename: str = "test.pdf", content: bytes = _PDF_BYTES):
    return {"file": (filename, io.BytesIO(content), "application/pdf")}


@pytest.mark.integration
class TestUploadDocument:
    async def test_upload_txt_returns_201(
        self, client: AsyncClient, auth_headers: dict
    ):
        resp = await client.post(
            "/api/v1/documents",
            files=_txt_upload(),
            headers=auth_headers,
        )
        assert resp.status_code == 201
        body = resp.json()
        assert body["mime_type"] == "text/plain"
        assert body["status"] == "pending"
        assert body["pii_detected"] is False
        assert "id" in body

    async def test_upload_deduplicates_same_content(
        self, client: AsyncClient, auth_headers: dict
    ):
        content = b"unique dedup content for test " + b"x" * 20
        r1 = await client.post(
            "/api/v1/documents",
            files={"file": ("a.txt", io.BytesIO(content), "text/plain")},
            headers=auth_headers,
        )
        r2 = await client.post(
            "/api/v1/documents",
            files={"file": ("b.txt", io.BytesIO(content), "text/plain")},
            headers=auth_headers,
        )
        assert r1.status_code == 201
        assert r2.status_code == 201
        assert r1.json()["id"] == r2.json()["id"]

    async def test_upload_oversized_file_returns_413(
        self, client: AsyncClient, auth_headers: dict
    ):
        big = b"x" * (52_428_801)
        resp = await client.post(
            "/api/v1/documents",
            files={"file": ("big.txt", io.BytesIO(big), "text/plain")},
            headers=auth_headers,
        )
        assert resp.status_code == 413

    async def test_upload_disallowed_mime_returns_415(
        self, client: AsyncClient, auth_headers: dict
    ):
        resp = await client.post(
            "/api/v1/documents",
            files={"file": ("photo.png", io.BytesIO(b"PNG"), "image/png")},
            headers=auth_headers,
        )
        assert resp.status_code == 415

    async def test_upload_without_token_returns_401(self, client: AsyncClient):
        resp = await client.post(
            "/api/v1/documents",
            files=_txt_upload(),
        )
        assert resp.status_code == 401


@pytest.mark.integration
class TestIngestUrl:
    async def test_ingest_url_returns_201(
        self, client: AsyncClient, auth_headers: dict
    ):
        resp = await client.post(
            "/api/v1/documents/url",
            json={"url": "https://example.com/sample-doc.pdf", "title": "Sample"},
            headers=auth_headers,
        )
        assert resp.status_code == 201
        body = resp.json()
        assert body["source_type"] == "url"
        assert body["title"] == "Sample"

    async def test_ingest_url_without_title_uses_url_as_title(
        self, client: AsyncClient, auth_headers: dict
    ):
        url = "https://example.com/notitle-doc.html"
        resp = await client.post(
            "/api/v1/documents/url",
            json={"url": url},
            headers=auth_headers,
        )
        assert resp.status_code == 201
        assert resp.json()["title"] == url


@pytest.mark.integration
class TestListDocuments:
    async def test_list_empty_returns_empty_items(
        self, client: AsyncClient, auth_headers: dict
    ):
        resp = await client.get("/api/v1/documents", headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["items"] == []

    async def test_list_shows_uploaded_document(
        self, client: AsyncClient, auth_headers: dict
    ):
        content = b"list-test content unique " + b"z" * 10
        await client.post(
            "/api/v1/documents",
            files={"file": ("list.txt", io.BytesIO(content), "text/plain")},
            headers=auth_headers,
        )
        resp = await client.get("/api/v1/documents", headers=auth_headers)
        assert resp.status_code == 200
        assert len(resp.json()["items"]) >= 1

    async def test_list_without_token_returns_401(self, client: AsyncClient):
        resp = await client.get("/api/v1/documents")
        assert resp.status_code == 401


@pytest.mark.integration
class TestGetDocument:
    async def test_get_existing_document(
        self, client: AsyncClient, auth_headers: dict
    ):
        content = b"get-by-id content " + b"y" * 10
        upload = await client.post(
            "/api/v1/documents",
            files={"file": ("get.txt", io.BytesIO(content), "text/plain")},
            headers=auth_headers,
        )
        doc_id = upload.json()["id"]
        resp = await client.get(f"/api/v1/documents/{doc_id}", headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["id"] == doc_id

    async def test_get_nonexistent_returns_404(
        self, client: AsyncClient, auth_headers: dict
    ):
        resp = await client.get(
            "/api/v1/documents/00000000-0000-0000-0000-000000000000",
            headers=auth_headers,
        )
        assert resp.status_code == 404

    async def test_get_other_users_document_returns_404(
        self, client: AsyncClient, auth_headers: dict
    ):
        """User B cannot see User A's document (returns 404, not 403)."""
        content = b"user-a private doc " + b"a" * 10
        upload = await client.post(
            "/api/v1/documents",
            files={"file": ("private.txt", io.BytesIO(content), "text/plain")},
            headers=auth_headers,
        )
        doc_id = upload.json()["id"]

        # Register and login as User B
        await client.post(
            "/api/v1/auth/register",
            json={"email": "user-b-xzqw@example.com", "password": "ValidPassword123!"},
        )
        login_b = await client.post(
            "/api/v1/auth/login",
            json={"email": "user-b-xzqw@example.com", "password": "ValidPassword123!"},
        )
        headers_b = {"Authorization": f"Bearer {login_b.json()['access_token']}"}

        resp = await client.get(f"/api/v1/documents/{doc_id}", headers=headers_b)
        assert resp.status_code == 404


@pytest.mark.integration
class TestDeleteDocument:
    async def test_delete_existing_document_returns_204(
        self, client: AsyncClient, auth_headers: dict
    ):
        content = b"delete-me content " + b"d" * 10
        upload = await client.post(
            "/api/v1/documents",
            files={"file": ("del.txt", io.BytesIO(content), "text/plain")},
            headers=auth_headers,
        )
        doc_id = upload.json()["id"]
        resp = await client.delete(f"/api/v1/documents/{doc_id}", headers=auth_headers)
        assert resp.status_code == 204

    async def test_deleted_document_no_longer_retrievable(
        self, client: AsyncClient, auth_headers: dict
    ):
        content = b"delete-and-get content " + b"e" * 10
        upload = await client.post(
            "/api/v1/documents",
            files={"file": ("del2.txt", io.BytesIO(content), "text/plain")},
            headers=auth_headers,
        )
        doc_id = upload.json()["id"]
        await client.delete(f"/api/v1/documents/{doc_id}", headers=auth_headers)
        resp = await client.get(f"/api/v1/documents/{doc_id}", headers=auth_headers)
        assert resp.status_code == 404

    async def test_delete_nonexistent_returns_404(
        self, client: AsyncClient, auth_headers: dict
    ):
        resp = await client.delete(
            "/api/v1/documents/00000000-0000-0000-0000-000000000000",
            headers=auth_headers,
        )
        assert resp.status_code == 404
