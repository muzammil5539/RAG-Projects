"""Pydantic schemas for API requests/responses."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, HttpUrl


# ---------- Auth ----------


class RegisterRequest(BaseModel):
    email: EmailStr
    password: Annotated[str, Field(min_length=12, max_length=128)]


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"


class RefreshRequest(BaseModel):
    refresh_token: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    email: EmailStr
    role: str
    organization_id: uuid.UUID | None = None
    created_at: datetime


# ---------- Documents ----------


class DocumentIngestUrlRequest(BaseModel):
    url: HttpUrl
    title: str | None = None


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    title: str
    source_type: str
    mime_type: str
    byte_size: int
    status: str
    pii_detected: bool
    pii_types: list[str] | None
    token_count: int | None
    chunk_count: int | None
    created_at: datetime
    purge_after: datetime


class DocumentListResponse(BaseModel):
    items: list[DocumentOut]
    next_cursor: str | None = None


# ---------- Summaries ----------


class CreateSummaryRequest(BaseModel):
    strategy: Literal["auto", "stuff", "map_reduce", "refine", "recursive"] = "auto"
    length: Literal["short", "medium", "long"] = "medium"
    model: str | None = None
    focus: str | None = Field(default=None, max_length=500)
    custom_words: int | None = Field(default=None, ge=50, le=4000)


class SummarySchema(BaseModel):
    """Structured output forced via `with_structured_output`. OWASP-LLM #1 mitigation."""

    tldr: str = Field(description="One-paragraph summary, ≤ 80 words")
    key_points: list[str] = Field(description="Bullet-point key takeaways")
    action_items: list[str] = Field(default_factory=list, description="Actionable next steps")
    entities: list[str] = Field(default_factory=list, description="Named entities mentioned")
    citations: list[str] = Field(default_factory=list, description="Source chunk identifiers")


class RoutingDecision(BaseModel):
    chosen_strategy: str
    reason: str
    estimated_cost_usd: float
    total_tokens: int
    overrides_applied: list[str] = Field(default_factory=list)


class SummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    document_id: uuid.UUID
    strategy: str
    model_primary: str
    model_final: str
    length: str
    routing_decision: dict | None
    content_md: str | None
    structured: dict | None
    token_in: int
    token_out: int
    cost_usd: float
    latency_ms: int | None
    status: str
    created_at: datetime


# ---------- Models / Usage ----------


class ModelOption(BaseModel):
    id: str
    label: str
    provider: Literal["openai", "anthropic"]


class ModelsResponse(BaseModel):
    primary: list[ModelOption]
    final_step: list[ModelOption]


class UsageResponse(BaseModel):
    date: datetime
    requests: int
    tokens: int
    cost_usd: float
    requests_limit: int
    cost_limit_usd: float


# ---------- Errors ----------


class ErrorResponse(BaseModel):
    code: str
    message: str
    details: dict | None = None
