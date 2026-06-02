# Implementation Progress — Document Summarizer

> **Resumability anchor.** Updated after every meaningful change. If context is lost, resume by reading this file top-to-bottom, then `docs/architecture.md`, then `PLAN.md`.

Last updated: Phase 6 complete — ZDR headers, output sanitization, upload rate limiting, security headers middleware, and CSP headers.

---

## Phase Status

| Phase | Status | Notes |
|-------|--------|-------|
| **Phase 1** Foundation Setup | 🟢 Complete | Monorepo, docker-compose, env, Dockerfiles, docs, CI baseline, pre-commit |
| **Phase 2** Core Backend | 🟢 Complete | All services, repos, routers, tests, CI jobs. |
| Phase 3 Document Processing Pipeline | 🟢 Complete | Loaders, PII, chunking, embeddings, Chroma, real ingest task, unit tests. |
| Phase 4 Summarization Engine | 🟢 Complete | 4 LangChain chains, AUTO routing, LLM-as-judge eval, real SSE, budget checks. |
| Phase 5 Frontend Development | 🟢 Complete | Next.js 14 App Router, auth, document management, summary creation + SSE stream. |
| Phase 6 Security Hardening | 🟢 Complete | ZDR headers, output sanitization, upload rate limit, security headers, CSP. |
| Phase 7 Testing & QA | ⚪ Not started | |
| Phase 8 Deployment & Monitoring | ⚪ Not started | |

Legend: ⚪ not started · 🟡 in progress · 🟢 complete · 🔴 blocked

---

## Architecture Decisions (locked)

1. LLM: OpenAI primary, Anthropic fallback (`with_fallbacks()`).
2. Models: `gpt-4o-mini` default; `gpt-4o` final reduce/refine; UI dropdown overrides.
3. Vector store: ChromaDB at `http://localhost:8000`.
4. Auth: built-in JWT (HS256, 15 min access / 7 day refresh).
5. File storage: PostgreSQL `bytea` columns.
6. Multi-tenancy: `organization_id` column added now (nullable).
7. Q&A: deferred to V1.1.
8. Hybrid summarization: deferred to V1.1.
9. Hosting: Vercel + Railway + Neon.
10. PII: detect-and-warn only + ZDR API headers.
11. Eval: flag-only, never blocks summary.
12. Retention: 12 weeks; Sunday 02:00 UTC purge.

---

## File Inventory

### Phase 1 — complete
- [x] `README.md`, `PROGRESS.md`, `.gitignore`, `.env.example`
- [x] `docker-compose.yml`, `Makefile`, `SECURITY.md`
- [x] `apps/api/pyproject.toml`, `apps/api/Dockerfile`
- [x] `apps/web/package.json`, `apps/web/Dockerfile`
- [x] `docs/architecture.md`, `docs/security.md`, `docs/data-retention.md`, `docs/api.md`
- [x] `.github/workflows/ci.yml`, `.pre-commit-config.yaml`

### Phase 2 — in progress
- [x] `apps/api/alembic.ini`
- [x] `apps/api/alembic/env.py`, `alembic/script.py.mako`
- [x] `apps/api/alembic/versions/0001_initial_schema.py` (baseline migration)
- [x] `src/doc_summarizer/__init__.py`
- [x] `src/doc_summarizer/config.py` (pydantic-settings)
- [x] `src/doc_summarizer/db/session.py`, `db/__init__.py`
- [x] `src/doc_summarizer/db/models.py` (8 tables, `organization_id`, `purge_after`)
- [x] `src/doc_summarizer/db/repositories/{user_repo,document_repo,audit_repo}.py`
- [x] `src/doc_summarizer/services/auth_service.py` (bcrypt + JWT)
- [x] `src/doc_summarizer/deps.py` (current user, role check)
- [x] `src/doc_summarizer/middleware/{request_id,rate_limit}.py`
- [x] `src/doc_summarizer/schemas/__init__.py` (all DTOs incl. `SummarySchema`)
- [x] `src/doc_summarizer/routers/{auth,health,models}.py`
- [x] `src/doc_summarizer/main.py` (FastAPI app factory)
- [x] `src/doc_summarizer/workers/celery_app.py` (beat schedule wired)
- [x] `src/doc_summarizer/workers/tasks.py` (purge live; ingest/summarize/evaluate stubs)
- [x] `src/doc_summarizer/services/document_service.py` (upload, dedup, PII flag)
- [x] `src/doc_summarizer/services/budget_service.py` (pre-flight checks)
- [x] `src/doc_summarizer/services/retention_service.py` (helper for `purge_after`)
- [x] `src/doc_summarizer/db/repositories/summary_repo.py`
- [x] `src/doc_summarizer/middleware/audit.py` (writes audit_logs row per AI call)
- [x] `src/doc_summarizer/routers/documents.py` (upload, list, get, delete)
- [x] `src/doc_summarizer/routers/summaries.py` (POST + SSE stream stub)
- [x] `src/doc_summarizer/routers/usage.py`
- [x] Wire `audit` middleware + `documents`/`summaries`/`usage` routers in `main.py`
- [x] `apps/api/tests/unit/test_auth_service.py` (13 cases: hash, verify, JWT roundtrip, jti, exp)
- [x] `apps/api/tests/unit/test_document_service.py` (9 cases: dedup, size guard, MIME guard, checksum, URL)
- [x] `apps/api/tests/integration/conftest.py` (Celery task autouse mock)
- [x] `apps/api/tests/integration/test_auth_router.py` (10 cases: register, login, refresh, cookies, 4xx)
- [x] `apps/api/tests/integration/test_documents_router.py` (12 cases: upload, dedup, 413, 415, list, get, delete, isolation)
- [x] `apps/api/tests/integration/test_summaries_router.py` (9 cases: create, model override, 404, dispatch, stream)
- [x] OpenAPI export → `packages/shared-types/api.d.ts` (CI step added)
- [x] `apps/api/pyproject.toml` — `asyncio_default_fixture_loop_scope = "session"` added

### Phase 3 — complete (loaders, splitters, embeddings, Chroma)
- [x] `src/doc_summarizer/services/ingestion_service.py` (PDF/DOCX/HTML/text/URL loaders)
- [x] `src/doc_summarizer/services/pii_service.py` (email, phone, SSN, credit card, IP regex)
- [x] `src/doc_summarizer/services/chunking_service.py` (RecursiveCharacterTextSplitter + tiktoken)
- [x] `src/doc_summarizer/services/embedding_service.py` (per-user Chroma collections, upsert + delete)
- [x] `src/doc_summarizer/workers/tasks.py` — `ingest_document` real pipeline (load → PII → chunk → embed)
- [x] `src/doc_summarizer/routers/documents.py` — DELETE now calls `delete_document_embeddings`
- [x] `apps/api/tests/unit/test_ingestion_service.py` (PDF/HTML/text/URL loaders, PII, chunking, embedding unit tests)
- [x] `apps/api/pyproject.toml` — `langchain-chroma>=0.1.4` added
### Phase 4 — complete (summarization engine)
- [x] `src/doc_summarizer/services/summarization_service.py` (stuff/map_reduce/refine/recursive + AUTO routing, cost model, markdown formatter)
- [x] `src/doc_summarizer/services/eval_service.py` (LLM-as-judge with `_EvalSchema` structured output)
- [x] `src/doc_summarizer/workers/tasks.py` — `summarize_document` + `evaluate_summary` real pipelines
- [x] `src/doc_summarizer/routers/summaries.py` — SSE stub replaced with poll-stream generator; budget pre-flight wired
- [x] `apps/api/tests/unit/test_summarization_service.py` (routing, cost, markdown, run_summary unit tests)
### Phase 5 — complete (Next.js frontend)
- [x] `apps/web/next.config.ts` (standalone output)
- [x] `apps/web/tsconfig.json`, `tailwind.config.ts`, `postcss.config.js`
- [x] `apps/web/.env.local.example`
- [x] `apps/web/app/globals.css` (CSS variables + prose styles)
- [x] `apps/web/app/layout.tsx` (root layout + Providers)
- [x] `apps/web/app/page.tsx` (redirect to /documents)
- [x] `apps/web/app/(auth)/login/page.tsx` + `register/page.tsx`
- [x] `apps/web/app/(app)/layout.tsx` (auth guard + nav)
- [x] `apps/web/app/(app)/documents/page.tsx` (list + file upload + URL ingest)
- [x] `apps/web/app/(app)/documents/[id]/page.tsx` (doc detail + summary creation form)
- [x] `apps/web/app/(app)/documents/[id]/summaries/[summaryId]/page.tsx` (SSE stream view)
- [x] `apps/web/components/ui/{button,input,textarea,card,badge,label}.tsx` (shadcn-compatible)
- [x] `apps/web/components/Providers.tsx` (TanStack Query)
- [x] `apps/web/components/DocumentCard.tsx` (status badge, delete)
- [x] `apps/web/components/SummaryStream.tsx` (live SSE, markdown render, routing decision)
- [x] `apps/web/lib/api.ts` (typed API client with auth headers)
- [x] `apps/web/lib/utils.ts` (cn, formatBytes, formatDate, formatCost)
- [x] `apps/web/store/auth.ts` (Zustand + persist)
- [x] `apps/web/hooks/useDocuments.ts`, `useSummaries.ts`, `useStream.ts`
### Phase 6 — complete (security hardening)
- [x] `src/doc_summarizer/services/summarization_service.py` — ZDR headers (`X-OpenAI-No-Store`, `anthropic-no-store`) added to `_build_llm()`
- [x] `src/doc_summarizer/services/eval_service.py` — ZDR headers added to judge `ChatOpenAI`
- [x] `src/doc_summarizer/workers/tasks.py` — `_sanitize_md()` strips `<script>` + JS event handlers from `content_md` before persisting
- [x] `src/doc_summarizer/routers/documents.py` — upload and URL endpoints rate-limited at 10/hour/user via `enforce_rate_limit`
- [x] `src/doc_summarizer/middleware/security_headers.py` — `SecurityHeadersMiddleware` (X-Content-Type-Options, X-Frame-Options, HSTS, Referrer-Policy, Permissions-Policy)
- [x] `src/doc_summarizer/main.py` — `SecurityHeadersMiddleware` registered
- [x] `apps/web/next.config.ts` — CSP + security response headers added via `headers()` config
### Phase 7 — pending (tests + load + a11y)
### Phase 8 — pending (deploy)

---

## How to Resume

1. Read this file (`PROGRESS.md`).
2. Read `PLAN.md` for the locked architecture, especially §4–§10.
3. Pick up at the first ⬜ unchecked file in the active phase.
4. After every change, update this file's checkboxes and the Phase Status table.

---

## Next concrete steps (Phase 7 — resume here)

Phase 6 is complete. Begin Phase 7: Testing & QA.

1. `apps/api/tests/unit/test_summarization_service.py` — verify ZDR headers are passed through in `_build_llm` mock.
2. `apps/api/tests/unit/test_tasks.py` — unit test `_sanitize_md()`: script removal, event handler stripping, safe content unchanged.
3. `apps/api/tests/integration/test_documents_router.py` — add rate limit test (11th upload returns 429).
4. Load test: Locust/k6 script hitting `/documents` upload at sustained rate.
5. Accessibility audit: Lighthouse a11y on login, documents list, and summary pages (target ≥ 90).

---

## Run Commands

```bash
make up        # docker compose up -d
make migrate   # alembic upgrade head
make test      # pytest unit + integration
make lint      # ruff + mypy + eslint
make purge     # manual retention purge run
make down      # stop stack
```
