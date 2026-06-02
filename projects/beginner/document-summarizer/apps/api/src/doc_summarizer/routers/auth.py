"""Auth router."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from doc_summarizer.config import get_settings
from doc_summarizer.db.repositories.user_repo import UserRepository
from doc_summarizer.db.session import get_db
from doc_summarizer.middleware.rate_limit import enforce_rate_limit, get_redis_client
from doc_summarizer.schemas import (
    LoginRequest,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UserOut,
)
from doc_summarizer.services import auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


def _client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _set_auth_cookies(response: Response, tokens: TokenResponse) -> None:
    settings = get_settings()
    secure = settings.environment == "production"
    response.set_cookie(
        "access_token",
        tokens.access_token,
        httponly=True,
        secure=secure,
        samesite="lax",
        max_age=settings.jwt_access_token_expire_minutes * 60,
    )
    response.set_cookie(
        "refresh_token",
        tokens.refresh_token,
        httponly=True,
        secure=secure,
        samesite="lax",
        max_age=settings.jwt_refresh_token_expire_days * 86_400,
    )


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def register(
    request: Request,
    body: RegisterRequest,
    session: Annotated[AsyncSession, Depends(get_db)],
    redis_client: Annotated[Redis, Depends(get_redis_client)],
) -> UserOut:
    await enforce_rate_limit(
        redis_client,
        f"rl:register:{_client_ip(request)}",
        max_calls=5,
        window_seconds=3600,
    )
    repo = UserRepository(session)
    if await repo.get_by_email(body.email):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="email already registered")

    user = await repo.create(
        email=body.email, password_hash=auth_service.hash_password(body.password)
    )
    await session.commit()
    return UserOut.model_validate(user)


@router.post("/login", response_model=TokenResponse)
async def login(
    request: Request,
    response: Response,
    body: LoginRequest,
    session: Annotated[AsyncSession, Depends(get_db)],
    redis_client: Annotated[Redis, Depends(get_redis_client)],
) -> TokenResponse:
    await enforce_rate_limit(
        redis_client,
        f"rl:login:{_client_ip(request)}",
        max_calls=10,
        window_seconds=3600,
    )

    user = await UserRepository(session).get_by_email(body.email)
    if user is None or not auth_service.verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid credentials")

    tokens = TokenResponse(
        access_token=auth_service.issue_access_token(user.id),
        refresh_token=auth_service.issue_refresh_token(user.id),
    )
    _set_auth_cookies(response, tokens)
    return tokens


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    response: Response,
    body: RefreshRequest,
    session: Annotated[AsyncSession, Depends(get_db)],
) -> TokenResponse:
    try:
        payload = auth_service.decode_token(body.refresh_token, expected_type="refresh")
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc

    import uuid as _uuid

    user = await UserRepository(session).get_by_id(_uuid.UUID(payload["sub"]))
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="user gone")

    tokens = TokenResponse(
        access_token=auth_service.issue_access_token(user.id),
        refresh_token=auth_service.issue_refresh_token(user.id),
    )
    _set_auth_cookies(response, tokens)
    return tokens
