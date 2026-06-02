# API Reference — Document Summarizer

REST + SSE. JSON bodies. Auth via `Authorization: Bearer <jwt>` or httpOnly cookie. OpenAPI spec auto-generated at `GET /openapi.json`.

Base URL (dev): `http://localhost:8001/api/v1`

## Auth

| Method | Path | Body | Returns |
|--------|------|------|---------|
| POST | `/auth/register` | `{email, password}` | `{user_id}` (5/h/IP) |
| POST | `/auth/login` | `{email, password}` | `{access_token, refresh_token}` (sets cookies) |
| POST | `/auth/refresh` | `{refresh_token}` | `{access_token, refresh_token}` |

## Documents

| Method | Path | Body | Returns |
|--------|------|------|---------|
| POST | `/documents` | multipart file OR `{url}` | 202 `{document_id, status, pii_detected, pii_types}` |
| GET | `/documents` | — | `{items: [...], next_cursor}` |
| GET | `/documents/{id}` | — | document metadata |
| DELETE | `/documents/{id}` | — | 204 |

## Summaries

| Method | Path | Body | Returns |
|--------|------|------|---------|
| POST | `/documents/{id}/summaries` | `{strategy, length, model?, focus?}` | 202 `{summary_id, routing_decision}` |
| GET | `/documents/{id}/summaries` | — | list |
| GET | `/summaries/{id}` | — | full summary + structured + eval flag |
| GET | `/summaries/{id}/stream` | — | **SSE** stream |

`strategy ∈ {auto, stuff, map_reduce, refine, recursive}`
`length ∈ {short, medium, long}` or `{custom_words: int}`
`model ∈` results of `GET /models`

## SSE event schema

```
event: stage
data: {"stage": "mapping", "chunk": 3, "total": 12}

event: token
data: {"text": "The document discusses..."}

event: done
data: {"summary_id": "uuid", "cost_usd": 0.0031, "tokens": 4200}

event: error
data: {"code": "BUDGET_EXCEEDED", "message": "Daily limit reached"}
```

## Other

| Method | Path | Returns |
|--------|------|---------|
| GET | `/models` | `{primary: [...], final_step: [...]}` |
| GET | `/evals/{summary_id}` | `{faithfulness, relevance, coherence, flagged}` |
| GET | `/usage/me` | today's tokens / cost / budget |
| GET | `/health` | `{status: "ok"}` |

## Error codes

| Code | HTTP | Meaning |
|------|------|---------|
| `UNAUTHENTICATED` | 401 | Missing/invalid JWT |
| `FORBIDDEN` | 403 | Tenant mismatch or role |
| `NOT_FOUND` | 404 | Resource missing or not yours |
| `RATE_LIMITED` | 429 | Sliding window exceeded |
| `BUDGET_EXCEEDED` | 402 | Daily USD/token cap hit |
| `FILE_TOO_LARGE` | 413 | > 50 MB |
| `UNSUPPORTED_MEDIA_TYPE` | 415 | MIME not in allowlist |
| `VALIDATION_ERROR` | 422 | Pydantic validation |
| `INTERNAL` | 500 | Unhandled (sent to Sentry) |
