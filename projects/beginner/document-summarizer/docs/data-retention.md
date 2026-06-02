# Data Retention — 12-Week Policy

Locked decision **D12**. All AI-facing user data is purged after **12 weeks (84 days)**.

## Scope

| Table | Retained for | Trigger column |
|-------|--------------|----------------|
| `documents` (incl. `raw_bytes`) | 12 weeks from `created_at` | `purge_after` |
| `chunks` | cascades from `documents` | — |
| `summaries` (incl. `content_md`, `structured`) | 12 weeks from `created_at` | `purge_after` |
| `evals` | cascades from `summaries` | — |
| `audit_logs` | 12 weeks from `created_at` | `purge_after` |
| Chroma vectors (collection per user) | deleted with parent document | — |

`purge_after = created_at + interval '84 days'` is computed at insert time and indexed.

## Schedule

- **Cron:** Celery beat — every Sunday at **02:00 UTC**.
- **Task:** `doc_summarizer.workers.tasks.purge_expired_data`.
- **Manual run:** `make purge` (admin only).

## Algorithm

1. Begin transaction.
2. Select `documents.id` where `purge_after <= NOW()`.
3. For each: delete Chroma entries (`collection=user_{user_id}`, `where={"document_id": id}`).
4. Delete `chunks`, `summaries`, `evals` (FK cascade).
5. Delete `documents` rows.
6. Separately delete `audit_logs` where `purge_after <= NOW()`.
7. Commit. Emit metrics: `purge.documents_deleted`, `purge.audit_logs_deleted`, `purge.chroma_deleted`.

## Failure handling

- Chroma delete failure → log + continue PG delete; orphaned Chroma rows reaped by next run via `where={"document_id": $not_in_pg}` sweep (added in Phase 6 hardening).
- Transaction rollback on PG delete failure; alert via Sentry.

## User-initiated deletion

`DELETE /api/v1/documents/{id}` performs the same cascade immediately, ignoring `purge_after`.

## GDPR / right-to-be-forgotten

Until Phase-6 admin tooling exists, contact instructions live in `SECURITY.md`. Admin endpoint `POST /admin/users/{id}/forget` will trigger full per-user purge.

## Verification

Phase 7 verification step 13 covers the manual-purge happy path. CI integration test seeds a row with `purge_after = NOW() - 1 day`, runs the task, asserts deletion.
