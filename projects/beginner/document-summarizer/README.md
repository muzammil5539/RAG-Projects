# Document Summarizer

> **Production-grade, multi-strategy document summarization platform** — Phase 1 of the AI Engineering Universe roadmap.

[![Phase](https://img.shields.io/badge/Phase-6%20of%208-blue?style=flat-square)](./PROGRESS.md)
[![Stack](https://img.shields.io/badge/Stack-FastAPI%20%7C%20Next.js%2014%20%7C%20LangChain-green?style=flat-square)](#tech-stack)
[![License](https://img.shields.io/badge/License-MIT-yellow?style=flat-square)](./LICENSE)

Upload any document (PDF · DOCX · TXT · Markdown · HTML) or a URL (≤ 50 MB) and receive a **structured summary** streamed live — with an automatic strategy selector, focus-area targeting, and LLM-as-judge faithfulness evaluation.

---

## Table of Contents

1. [What It Does](#what-it-does)
2. [Screenshots](#screenshots)
3. [Summarization Strategies](#summarization-strategies)
4. [Architecture](#architecture)
5. [Tech Stack](#tech-stack)
6. [Repository Layout](#repository-layout)
7. [Quick Start](#quick-start)
8. [Usage Walkthrough](#usage-walkthrough)
9. [API Reference](#api-reference)
10. [Configuration](#configuration)
11. [Security Features](#security-features)
12. [Known Deficiencies](#known-deficiencies)
13. [Implementation Progress](#implementation-progress)
14. [Documentation Index](#documentation-index)

---

## What It Does

| Feature | Detail |
|---------|--------|
| **Document ingestion** | PDF, DOCX, TXT, Markdown, HTML, URL (≤ 50 MB) |
| **Auto strategy routing** | Token-count-based chain selection (Stuff / Map-Reduce / Refine / Recursive) |
| **Structured output** | TL;DR · Key Points · Action Items · Named Entities |
| **Live streaming** | SSE stream — watch tokens arrive in real-time |
| **PII detection** | Email, phone, SSN, credit card, IP regex scan before embedding |
| **LLM fallback** | OpenAI primary → Anthropic Claude automatic fallback |
| **LLM-as-judge** | Async faithfulness, relevance, coherence scoring (flag-only) |
| **JWT Auth** | HS256, 15-min access / 7-day refresh, httpOnly cookies |
| **Zero-data-retention** | `X-OpenAI-No-Store` + `anthropic-no-store` headers on every call |
| **Retention policy** | 12-week automatic purge via Celery beat |

---

## Screenshots

### 1 · Login Page

The entry point for returning users. Clean JWT-authenticated flow with httpOnly cookie support.

![Login page](./screenshots/01_login_page.png)

> ①&nbsp;Email field &nbsp;&nbsp;②&nbsp;Password field &nbsp;&nbsp;③&nbsp;Sign in button &nbsp;&nbsp;④&nbsp;Register link for new users

---

### 2 · Register New Account

Create an account in seconds. Password minimum is 12 characters (enforced client-side + server-side).

![Register page](./screenshots/02_register_page.png)

> ①&nbsp;Full name &nbsp;&nbsp;②&nbsp;Email &nbsp;&nbsp;③&nbsp;Password &nbsp;&nbsp;④&nbsp;Confirm password

---

### 3 · Documents Dashboard

The main hub — upload new files, ingest URLs, and see all your documents with status, token count, and chunk count at a glance.

![Documents dashboard](./screenshots/03_documents_dashboard.png)

> ①&nbsp;Upload zone (drag-drop or click) &nbsp;&nbsp;②&nbsp;`documentation.html` — Ready, 8,275 tokens, 45 chunks &nbsp;&nbsp;③&nbsp;`LearningPath.md` — Ready, 2,526 tokens, 9 chunks &nbsp;&nbsp;④&nbsp;File-type + URL ingest tabs

---

### 4 · Document Detail & Create Summary Form

Click any document to see its metadata and create a new summary. Choose strategy, length, and optional focus area.

![Document detail](./screenshots/04_document_detail.png)

> ①&nbsp;Document metadata (Status / Type / Size / Tokens / Chunks) &nbsp;&nbsp;②&nbsp;Strategy selector (Auto / Stuff / Map-Reduce / Refine / Recursive) &nbsp;&nbsp;③&nbsp;Length selector (Short / Medium / Long) &nbsp;&nbsp;④&nbsp;Focus area textbox + Summarize button

---

### 5 · Summary Form — Auto Strategy Selected

AUTO routing with Medium length and a focus area set. The system will pick the optimal chain at runtime.

![Summary form with Auto selected](./screenshots/05_summary_form_auto.png)

> ①&nbsp;Auto strategy button (active) &nbsp;&nbsp;②&nbsp;Medium length selected &nbsp;&nbsp;③&nbsp;Focus area: "Key learning milestones and skill progression" &nbsp;&nbsp;④&nbsp;Summarize button

---

### 6 · Live SSE Streaming

Hit Summarize and watch the summary stream in real-time via Server-Sent Events. The status badge transitions: `pending → streaming → completed`.

![Summary streaming](./screenshots/06_summary_streaming.png)

> ①&nbsp;Summary heading &nbsp;&nbsp;②&nbsp;Status badge: `streaming` &nbsp;&nbsp;③&nbsp;Routing decision card showing selected strategy + token count

---

### 7 · AUTO Strategy Result — LearningPath.md

Completed summary with routing decision exposed. For 2,526 tokens the AUTO router selected **Stuff** (single-pass). Structured output includes Summary, Key Points, Action Items, and Entities.

![Auto strategy result](./screenshots/07_summary_auto_result.png)

> ①&nbsp;Status badges: `completed · auto · medium · gpt-4o-mini` &nbsp;&nbsp;②&nbsp;Routing Decision card (strategy=stuff, tokens=2,526) &nbsp;&nbsp;③&nbsp;Summary paragraph &nbsp;&nbsp;④&nbsp;Key Points bulleted list

---

### 8 · Map-Reduce Strategy Result

Explicitly selected Map-Reduce strategy with Medium length — each of the 9 chunks is mapped independently before a reduce step combines them.

![Map-Reduce result](./screenshots/08_summary_mapreduce_result.png)

> ①&nbsp;Status badges: `completed · map_reduce · medium · gpt-4o-mini` &nbsp;&nbsp;②&nbsp;Routing Decision card &nbsp;&nbsp;③&nbsp;Combined summary content from parallel map + reduce pass

---

### 9 · Refine Strategy Result — documentation.html (8,275 tokens)

Refine strategy on the larger HTML document with Long length and a focused prompt. The LLM iteratively refines the summary across all 45 chunks.

![Refine strategy result](./screenshots/09_summary_refine_result.png)

> ①&nbsp;Status badges: `completed · refine · long · gpt-4o-mini` &nbsp;&nbsp;②&nbsp;Routing Decision card &nbsp;&nbsp;③&nbsp;Long-form structured summary

---

## Summarization Strategies

The AUTO router selects a chain based on total document token count. Users can override at runtime.

| Strategy | Token Range | Mechanism | Best For |
|----------|-------------|-----------|----------|
| **Stuff** | ≤ 3,000 | Single LLM call with full document | Short docs, notes, transcripts |
| **Map-Reduce** | 3,001 – 20,000 | Parallel map per chunk → combine reduce | Factual, parallelizable docs |
| **Refine** | 20,001 – 50,000 | Sequential refinement across chunks | Narrative, coherent prose |
| **Recursive** | > 50,000 | Two-level map-reduce | Very large reports, books |

All chains use `with_structured_output(SummarySchema)` (Pydantic) to guarantee the JSON shape returned. The final reduce/refine step upgrades to `gpt-4o` for higher-quality synthesis unless overridden.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│  Client (Next.js 14 · EventSource SSE)                          │
└──────────────────┬───────────────────────────────────────────────┘
                   │ HTTP / SSE
┌──────────────────▼───────────────────────────────────────────────┐
│  FastAPI  :8001   (routers → services → repositories → Postgres) │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────────────┐   │
│  │ Auth router  │  │ Docs router  │  │ Summaries router     │   │
│  └──────────────┘  └──────┬───────┘  └──────────┬───────────┘   │
│                            │                      │               │
│  ┌─────────────────────────▼──────────────────────▼───────────┐  │
│  │  Services layer                                             │  │
│  │  IngestionService · ChunkingService · EmbeddingService     │  │
│  │  SummarizationService · EvalService · BudgetService        │  │
│  └─────────────────┬────────────────────┬───────────────────┘   │
│                    │                    │                         │
│         ┌──────────▼──────┐   ┌─────────▼──────┐                │
│         │ Celery Worker   │   │  LangChain LCEL │                │
│         │ ingest_document │   │  stuff chain    │                │
│         │ summarize_doc   │   │  map_reduce     │                │
│         │ evaluate_summ   │   │  refine chain   │                │
│         │ purge_old_docs  │   │  recursive      │                │
│         └────────┬────────┘   └─────────┬───────┘               │
└──────────────────┼──────────────────────┼───────────────────────┘
                   │                      │
       ┌───────────▼───┐     ┌────────────▼────────────────────┐
       │  Redis :6379  │     │  AI Providers                   │
       │  broker+cache │     │  OpenAI (primary) gpt-4o-mini   │
       └───────────────┘     │  Anthropic (fallback) claude-*  │
                             └─────────────────────────────────┘
       ┌───────────────┐     ┌─────────────────┐
       │ PostgreSQL    │     │ ChromaDB :8000   │
       │ :5432  users  │     │ per-user         │
       │ documents     │     │ vector store     │
       │ summaries     │     │ (embeddings)     │
       │ chunks        │     └─────────────────┘
       │ audit_logs    │
       └───────────────┘
```

### Layered Backend

```
routers/ → services/ → repositories/ → db (PostgreSQL)
               ↓
             ai/
              ├── provider_factory  → OpenAI | Anthropic (with_fallbacks)
              ├── loaders / splitters / embeddings
              ├── chains/  (stuff, map_reduce, refine, recursive)
              ├── router   (RunnableBranch on token count)
              ├── guardrails (sanitize, PII filter, output sanitizer)
              └── chroma_store (HttpClient, per-user collection)
```

**Key invariant:** tenant filter (`user_id`, `org_id`) is enforced inside repositories and inside Chroma queries — never at the router layer.

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| **Frontend** | Next.js 14 App Router · TypeScript · Tailwind CSS · shadcn/ui · TanStack Query · Zustand · EventSource (SSE) |
| **Backend API** | FastAPI 0.115 · Python 3.12 · SQLAlchemy 2.0 async · Alembic · Pydantic v2 |
| **Task Queue** | Celery 5 · Redis 7 (broker + result backend + rate-limit store) |
| **AI / ML** | LangChain 0.3.x LCEL · OpenAI (`gpt-4o-mini`, `gpt-4o`, `text-embedding-3-small`) · Anthropic (`claude-3-5-haiku`, `claude-3-7-sonnet`) |
| **Vector Store** | ChromaDB 0.5.20 (HttpClient, per-user collections) |
| **Database** | PostgreSQL 16 (Neon in production) |
| **Security** | JWT HS256 · bcrypt · ZDR API headers · CSP · HSTS · rate-limiting |
| **Dev Tooling** | Docker Compose · Makefile · pre-commit · ruff · mypy · ESLint · pytest |
| **Hosting** | Vercel (web) · Railway (api/worker/beat/chroma/redis) · Neon (postgres) |

---

## Repository Layout

```
document-summarizer/
├── apps/
│   ├── api/                          # FastAPI + Celery backend
│   │   ├── src/doc_summarizer/
│   │   │   ├── config.py             # pydantic-settings env config
│   │   │   ├── main.py               # FastAPI app factory
│   │   │   ├── db/
│   │   │   │   ├── models.py         # SQLAlchemy models (8 tables)
│   │   │   │   └── repositories/     # user_repo, document_repo, summary_repo, audit_repo
│   │   │   ├── routers/              # auth, documents, summaries, health, models, usage
│   │   │   ├── services/
│   │   │   │   ├── ingestion_service.py      # PDF/DOCX/HTML/text/URL loaders
│   │   │   │   ├── pii_service.py            # regex PII detection
│   │   │   │   ├── chunking_service.py       # RecursiveCharacterTextSplitter + tiktoken
│   │   │   │   ├── embedding_service.py      # OpenAI embeddings → ChromaDB
│   │   │   │   ├── summarization_service.py  # 4 LangChain chains + AUTO router
│   │   │   │   ├── eval_service.py           # LLM-as-judge faithfulness scorer
│   │   │   │   ├── budget_service.py         # pre-flight token/cost checks
│   │   │   │   └── retention_service.py      # purge_after helpers
│   │   │   ├── workers/
│   │   │   │   ├── celery_app.py             # Celery + beat schedule
│   │   │   │   └── tasks.py                  # ingest, summarize, evaluate, purge
│   │   │   └── middleware/                   # request_id, rate_limit, audit, security_headers
│   │   └── tests/                            # unit + integration (pytest)
│   └── web/                          # Next.js 14 frontend
│       ├── app/
│       │   ├── (auth)/login/         # login page
│       │   ├── (auth)/register/      # register page
│       │   └── (app)/documents/      # list + detail + summary stream
│       ├── components/               # DocumentCard, SummaryStream, UI primitives
│       ├── hooks/                    # useDocuments, useSummaries, useStream
│       ├── lib/                      # api.ts (typed client), utils.ts
│       └── store/                    # Zustand auth store
├── packages/
│   └── shared-types/                 # OpenAPI-generated TypeScript types
├── infra/
│   └── docker/                       # Dockerfiles (api, web, worker)
├── docs/                             # architecture.md, api.md, security.md, data-retention.md
├── screenshots/                      # annotated UI screenshots
├── docker-compose.yml                # full local stack (7 services)
├── Makefile                          # up / migrate / test / lint / purge / down
└── PROGRESS.md                       # implementation resumability anchor
```

---

## Quick Start

### Prerequisites

- Docker Desktop (or `docker` + `docker compose` v2)
- OpenAI API key (required)
- Anthropic API key (optional — enables automatic fallback)

### Steps

```bash
# 1. Clone and enter the project
cd projects/beginner/document-summarizer

# 2. Configure environment
cp .env.example .env
# Edit .env — set OPENAI_API_KEY and SECRET_KEY at minimum

# 3. Start all 7 services
make up
# Starts: postgres, redis, chromadb, api, worker, beat, web

# 4. Apply database migrations
make migrate

# 5. Open the app
open http://localhost:3000
```

> **Note on Windows:** use `start http://localhost:3000` or open manually in a browser.

### Service Ports

| Service | Port | Description |
|---------|------|-------------|
| web | 3000 | Next.js frontend |
| api | 8001 | FastAPI REST + SSE |
| chromadb | 8000 | Vector store HTTP |
| postgres | 5432 | Primary database |
| redis | 6379 | Broker + cache |

---

## Usage Walkthrough

### 1. Register & Login

Navigate to `http://localhost:3000` — you'll be redirected to `/login`. Click **Register** to create an account (password must be ≥ 12 characters).

### 2. Upload a Document

From the **Documents** page, drag-and-drop a file into the upload zone or click to browse. Supported formats: `PDF`, `DOCX`, `TXT`, `MD`, `HTML`. Max size: 50 MB.

Alternatively, click **From URL** to ingest a web page by URL.

### 3. Wait for Ingestion

The document goes through an async pipeline:

```
Upload → PII scan → Chunking (RecursiveCharacterTextSplitter)
       → OpenAI embeddings → ChromaDB upsert → Status: Ready
```

Refresh the page; the card status changes from **Pending → Processing → Ready**.

### 4. Create a Summary

Click the document card to open its detail page. Choose:

- **Strategy**: Auto (recommended) · Stuff · Map-Reduce · Refine · Recursive
- **Length**: Short · Medium · Long
- **Focus area** (optional): narrows the summary prompt
- **Model override** (optional): defaults to `gpt-4o-mini`

Click **Summarize** — you're redirected to a live SSE stream page.

### 5. Read the Structured Result

Once complete, you see:

| Section | Content |
|---------|---------|
| Routing Decision | Which strategy was selected and why |
| Summary | The TL;DR paragraph |
| Key Points | 4–8 bulleted highlights |
| Action Items | Concrete next steps |
| Entities Mentioned | Named entities found in the document |

---

## API Reference

Base URL (dev): `http://localhost:8001/api/v1`  
OpenAPI interactive docs: `http://localhost:8001/docs`

### Auth

| Method | Path | Body | Returns |
|--------|------|------|---------|
| POST | `/auth/register` | `{email, password}` | `{user_id}` (5/h/IP limit) |
| POST | `/auth/login` | `{email, password}` | `{access_token, refresh_token}` + cookies |
| POST | `/auth/refresh` | `{refresh_token}` | new token pair |

### Documents

| Method | Path | Notes |
|--------|------|-------|
| POST | `/documents` | multipart file OR `{url}` — 10/h/user limit |
| GET | `/documents` | cursor-paginated list |
| GET | `/documents/{id}` | metadata, status, token count |
| DELETE | `/documents/{id}` | removes DB rows + Chroma embeddings |

### Summaries

| Method | Path | Notes |
|--------|------|-------|
| POST | `/documents/{id}/summaries` | `{strategy, length, model?, focus?}` → 202 + SSE redirect |
| GET | `/documents/{id}/summaries` | summary list |
| GET | `/summaries/{id}` | full result + eval flags |
| GET | `/summaries/{id}/stream` | **SSE** live token stream |

### SSE Event Schema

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

### Error Codes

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
| `INTERNAL` | 500 | Unhandled exception |

---

## Configuration

All values are read from `.env` (see `.env.example`).

| Variable | Default | Description |
|----------|---------|-------------|
| `OPENAI_API_KEY` | — | **Required.** Primary LLM provider |
| `ANTHROPIC_API_KEY` | — | Optional. Enables automatic fallback |
| `SECRET_KEY` | — | **Required.** JWT signing secret (≥ 32 chars) |
| `DATABASE_URL` | `postgresql+asyncpg://...` | Postgres async URL |
| `REDIS_URL` | `redis://localhost:6379/0` | Redis connection |
| `CHROMA_HOST` | `localhost` | ChromaDB host |
| `CHROMA_PORT` | `8000` | ChromaDB port |
| `DEFAULT_MODEL` | `gpt-4o-mini` | Default summarization model |
| `FINAL_STEP_MODEL` | `gpt-4o` | Model for final reduce/refine step |
| `MAX_UPLOAD_BYTES` | `52428800` | 50 MB upload limit |
| `CHUNK_SIZE` | `512` | Tokens per chunk |
| `CHUNK_OVERLAP` | `64` | Chunk overlap in tokens |
| `STUFF_MAX_TOKENS` | `3000` | AUTO threshold: ≤ → Stuff |
| `MAP_REDUCE_MAX_TOKENS` | `20000` | AUTO threshold: ≤ → Map-Reduce |
| `REFINE_MAX_TOKENS` | `50000` | AUTO threshold: ≤ → Refine |
| `DAILY_BUDGET_USD` | `5.00` | Per-user daily spending cap |
| `RETENTION_WEEKS` | `12` | Auto-purge age |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `15` | JWT access token lifetime |
| `REFRESH_TOKEN_EXPIRE_DAYS` | `7` | JWT refresh token lifetime |

---

## Security Features

| Control | Implementation |
|---------|---------------|
| **Zero-data-retention** | `X-OpenAI-No-Store: true` + `anthropic-no-store: true` on every LLM call |
| **Prompt injection prevention** | All user content injected via `ChatPromptTemplate` variables — never f-strings |
| **Output sanitization** | `_sanitize_md()` strips `<script>` tags and JS event handlers before DB persist |
| **PII detection** | Regex scan for email / phone / SSN / credit card / IP before embedding |
| **Rate limiting** | Upload: 10/h/user; Auth register: 5/h/IP; via Redis sliding window |
| **Security headers** | `X-Content-Type-Options`, `X-Frame-Options`, `HSTS`, `Referrer-Policy`, `Permissions-Policy` |
| **CSP headers** | Next.js `headers()` config with strict `Content-Security-Policy` |
| **Audit log** | Every AI call stores `sha256(input)` — never raw input text |
| **Tenant isolation** | `user_id` / `org_id` filter enforced in repository layer and Chroma queries |
| **JWT** | HS256, short-lived access tokens, rotating refresh tokens, `jti` blacklisting |

---

## Known Deficiencies

These are honest gaps in the current V1 implementation:

| Area | Issue | Planned Fix |
|------|-------|-------------|
| **Testing** | Phase 7 not started — no load tests, no a11y audit | Phase 7 |
| **Deployment** | Phase 8 not started — no prod deployment, no monitoring | Phase 8 |
| **Q&A / RAG** | Follow-up question answering over summarized docs not implemented | V1.1 |
| **Hybrid summarization** | Segment-based hybrid chains deferred | V1.1 |
| **Real-time status push** | Document list requires manual refresh to see ingestion status change | WebSocket or polling |
| **Summary history UI** | No list of past summaries on the document detail page | UI work needed |
| **Recursive strategy** | Only supports up to 2 levels; very large documents (> 200k tokens) may fail budget checks | Adaptive levels |
| **File storage** | Documents stored as `bytea` in PostgreSQL — not suitable for very large files at scale | S3 / object storage migration |
| **Multi-tenancy** | `organization_id` column exists but multi-org flows are not implemented | V1.1 |
| **Streaming reliability** | SSE stream has no heartbeat; long-running refine jobs may hit browser timeout | Heartbeat event |
| **Anthropic structured output** | `with_structured_output` not fully tested with Anthropic fallback | Integration test needed |

---

## Implementation Progress

| Phase | Status | Notes |
|-------|--------|-------|
| Phase 1 — Foundation Setup | 🟢 Complete | Monorepo, Docker, env, CI, pre-commit |
| Phase 2 — Core Backend | 🟢 Complete | All services, repos, routers, 34 tests |
| Phase 3 — Document Processing | 🟢 Complete | Loaders, PII, chunking, embeddings, ChromaDB |
| Phase 4 — Summarization Engine | 🟢 Complete | 4 LCEL chains, AUTO router, LLM-as-judge, SSE |
| Phase 5 — Frontend | 🟢 Complete | Next.js 14 App Router, auth, doc management, SSE stream |
| Phase 6 — Security Hardening | 🟢 Complete | ZDR headers, sanitization, rate limiting, CSP |
| Phase 7 — Testing & QA | ⚪ Not started | Load tests, a11y audit |
| Phase 8 — Deployment | ⚪ Not started | Vercel + Railway + Neon |

See [`PROGRESS.md`](./PROGRESS.md) for the complete file-level checklist.

---

## Documentation Index

| Document | Description |
|----------|-------------|
| [`PROGRESS.md`](./PROGRESS.md) | Phase status and file-level implementation checklist (resumability anchor) |
| [`docs/architecture.md`](./docs/architecture.md) | System architecture, service map, and key invariants |
| [`docs/api.md`](./docs/api.md) | API reference (REST + SSE) |
| [`docs/security.md`](./docs/security.md) | Security checklist and threat model |
| [`docs/data-retention.md`](./docs/data-retention.md) | 12-week retention policy and purge schedule |
| [`SECURITY.md`](./SECURITY.md) | Vulnerability disclosure policy |

---

## License

MIT — see `LICENSE`.
