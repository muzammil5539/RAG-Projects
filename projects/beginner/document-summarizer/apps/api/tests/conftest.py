"""Top-level pytest fixtures shared by all test suites.

Environment variables must be set BEFORE any app module is imported because
session.py and config.py execute at module level.
"""

from __future__ import annotations

import os
import uuid
from typing import AsyncGenerator
from unittest.mock import MagicMock

# ── Env vars required before any app import ──────────────────────────────────
os.environ.setdefault("JWT_SECRET", "test-secret-key-for-pytest-needs-32-chars!!")
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://test:test@localhost:5432/test")
os.environ.setdefault("DATABASE_URL_SYNC", "postgresql+psycopg2://test:test@localhost:5432/test")

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from testcontainers.postgres import PostgresContainer

from doc_summarizer.db.session import Base, get_db
from doc_summarizer.main import create_app
from doc_summarizer.middleware.rate_limit import get_redis_client


# ── Fake Redis pipeline (always allows; count = 1 < any limit) ───────────────

class _FakePipeline:
    """Stub Redis pipeline; zcard always returns 1 so rate limits are never hit."""

    async def execute(self) -> list:
        return [0, 1, 1, True]  # zrem, zadd, zcard=1, expire

    def __getattr__(self, name: str):
        def _noop(*args, **kwargs):
            return self
        return _noop


class _FakeRedis:
    def pipeline(self) -> _FakePipeline:
        return _FakePipeline()


# ── Session-scoped DB ─────────────────────────────────────────────────────────

@pytest.fixture(scope="session")
def pg_container():
    with PostgresContainer("postgres:16-alpine") as container:
        yield container


@pytest.fixture(scope="session")
def pg_url(pg_container: PostgresContainer) -> str:
    return pg_container.get_connection_url().replace(
        "postgresql+psycopg2", "postgresql+asyncpg"
    )


@pytest_asyncio.fixture(scope="session")
async def test_engine(pg_url: str):
    engine = create_async_engine(pg_url, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


# ── Per-test session (rolls back after each test for isolation) ───────────────

@pytest_asyncio.fixture
async def db_session(test_engine) -> AsyncGenerator[AsyncSession, None]:
    factory = async_sessionmaker(test_engine, expire_on_commit=False, autoflush=False)
    async with factory() as session:
        yield session
        await session.rollback()


# ── HTTP test client with dependency overrides ────────────────────────────────

@pytest_asyncio.fixture
async def client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    app = create_app()

    async def _override_db() -> AsyncGenerator[AsyncSession, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_redis_client] = lambda: _FakeRedis()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac

    app.dependency_overrides.clear()


# ── Auth helpers ──────────────────────────────────────────────────────────────

@pytest_asyncio.fixture
async def user_creds(client: AsyncClient) -> dict:
    """Register a unique user per test; return {email, password, id, role, …}."""
    email = f"tester-{uuid.uuid4().hex[:8]}@example.com"
    password = "ValidPassword123!"
    resp = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password},
    )
    assert resp.status_code == 201, resp.text
    return {"email": email, "password": password, **resp.json()}


@pytest_asyncio.fixture
async def auth_headers(client: AsyncClient, user_creds: dict) -> dict:
    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": user_creds["email"], "password": user_creds["password"]},
    )
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}
