# Architecture — Document Summarizer

Authoritative reference for the V1 implementation. Mirrors `PLAN.md` decisions; update both together.

## 1. Stack

- **Frontend:** Next.js 14 App Router, TypeScript, Tailwind, shadcn/ui, TanStack Query, Zustand, EventSource (SSE).
- **Backend:** FastAPI 0.115, Python 3.12, SQLAlchemy 2.0 async, Alembic, Pydantic v2, Celery 5.
- **Data:** PostgreSQL 16 (Neon in prod), ChromaDB 0.5.20 (`http://localhost:8000`), Redis 7.
- **AI:** LangChain 0.3.x LCEL; OpenAI primary (`gpt-4o-mini`, `gpt-4o`, `text-embedding-3-small`); Anthropic fallback (`claude-3-5-haiku`, `claude-3-7-sonnet`).
- **Hosting:** Vercel (web) + Railway (api/worker/beat/chroma/redis) + Neon (postgres).

## 2. Service map

```
docker-compose
├── postgres      :5432   data store
├── redis         :6379   rate limiter + Celery broker/backend
├── chromadb      :8000   vector store (HttpClient)
├── api           :8001   FastAPI (uvicorn)
├── worker         —     Celery worker (ingest, summarize, evaluate, purge)
├── beat           —     Celery beat scheduler (Sunday 02:00 UTC purge)
└── web           :3000   Next.js
```

## 3. Layered backend

```
routers/    →   services/    →   repositories/   →   db (PG)
                     ↓
                    ai/  ─┬─ provider_factory  →  OpenAI | Anthropic
                          ├─ loaders / splitters / embeddings
                          ├─ chains/ (stuff, map_reduce, refine, recursive)
                          ├─ router (RunnableBranch)
                          ├─ guardrails (sanitize, PII, output filter)
                          └─ chroma_store (HttpClient, per-user collection)
```

Tenant filter (`user_id`, `org_id`) is enforced **inside repositories and inside Chroma queries**, never at the router layer.

## 4. Key invariants

- Document content is wrapped in `<document>...</document>` delimiters in the **user** message — never in the system role.
- Every chain final step uses `with_structured_output(SummarySchema)`.
- Every LLM call sends ZDR headers (`X-OpenAI-No-Store: true`, `anthropic-no-store: true`).
- Every Chroma query passes `where={"user_id": uid}`.
- Every audit log row stores `sha256(input)`, never raw input text.
- Faithfulness scores **flag**, never block.

## 5. Data flow

See `PLAN.md` §5 for the full Mermaid sequence. Summary path: client → FastAPI → BudgetService pre-flight → Celery enqueue → router → LCEL chain → astream → SSE → persist summary → enqueue evaluator (async).

## 6. Resumability

`PROGRESS.md` is the live anchor. Update the phase table and file inventory after every meaningful change. `docs/runbooks/` holds incident playbooks.
