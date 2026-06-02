"""Integration tests for the auth router."""

from __future__ import annotations

import pytest
from httpx import AsyncClient


@pytest.mark.integration
class TestRegister:
    async def test_register_returns_user_fields(self, client: AsyncClient):
        resp = await client.post(
            "/api/v1/auth/register",
            json={"email": "newuser@example.com", "password": "ValidPassword123!"},
        )
        assert resp.status_code == 201
        body = resp.json()
        assert body["email"] == "newuser@example.com"
        assert body["role"] == "user"
        assert "id" in body
        assert "password_hash" not in body

    async def test_register_duplicate_email_returns_409(self, client: AsyncClient):
        payload = {"email": "dup@example.com", "password": "ValidPassword123!"}
        r1 = await client.post("/api/v1/auth/register", json=payload)
        assert r1.status_code == 201
        r2 = await client.post("/api/v1/auth/register", json=payload)
        assert r2.status_code == 409

    async def test_register_password_too_short_returns_422(self, client: AsyncClient):
        resp = await client.post(
            "/api/v1/auth/register",
            json={"email": "short@example.com", "password": "tooshort"},
        )
        assert resp.status_code == 422

    async def test_register_invalid_email_returns_422(self, client: AsyncClient):
        resp = await client.post(
            "/api/v1/auth/register",
            json={"email": "not-an-email", "password": "ValidPassword123!"},
        )
        assert resp.status_code == 422


@pytest.mark.integration
class TestLogin:
    async def test_login_returns_tokens(
        self, client: AsyncClient, user_creds: dict
    ):
        resp = await client.post(
            "/api/v1/auth/login",
            json={"email": user_creds["email"], "password": user_creds["password"]},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert "access_token" in body
        assert "refresh_token" in body
        assert body["token_type"] == "bearer"

    async def test_login_wrong_password_returns_401(
        self, client: AsyncClient, user_creds: dict
    ):
        resp = await client.post(
            "/api/v1/auth/login",
            json={"email": user_creds["email"], "password": "WrongPassword999!"},
        )
        assert resp.status_code == 401

    async def test_login_unknown_email_returns_401(self, client: AsyncClient):
        resp = await client.post(
            "/api/v1/auth/login",
            json={"email": "ghost@example.com", "password": "ValidPassword123!"},
        )
        assert resp.status_code == 401

    async def test_login_sets_cookies(
        self, client: AsyncClient, user_creds: dict
    ):
        resp = await client.post(
            "/api/v1/auth/login",
            json={"email": user_creds["email"], "password": user_creds["password"]},
        )
        assert resp.status_code == 200
        assert "access_token" in resp.cookies or "access_token" in resp.headers.get(
            "set-cookie", ""
        )


@pytest.mark.integration
class TestRefresh:
    async def test_refresh_returns_new_tokens(
        self, client: AsyncClient, user_creds: dict
    ):
        login = await client.post(
            "/api/v1/auth/login",
            json={"email": user_creds["email"], "password": user_creds["password"]},
        )
        refresh_token = login.json()["refresh_token"]
        resp = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": refresh_token},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert "access_token" in body
        assert body["access_token"] != login.json()["access_token"]

    async def test_refresh_with_access_token_returns_401(
        self, client: AsyncClient, user_creds: dict
    ):
        login = await client.post(
            "/api/v1/auth/login",
            json={"email": user_creds["email"], "password": user_creds["password"]},
        )
        access_token = login.json()["access_token"]
        resp = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": access_token},
        )
        assert resp.status_code == 401

    async def test_refresh_with_garbage_token_returns_401(self, client: AsyncClient):
        resp = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": "not.a.jwt"},
        )
        assert resp.status_code == 401
