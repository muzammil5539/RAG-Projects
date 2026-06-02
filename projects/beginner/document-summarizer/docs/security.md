# Security — Document Summarizer

Mapping of `SecurityBestPractices.md` controls to this project. Every row is a release blocker; status updated as Phase 6 progresses.

## §7 Pre-launch checklist

| Item | Status | Owner / Notes |
|------|:------:|---------------|
| `.env` in `.gitignore`; `.env.example` committed | ✅ | Phase 1 |
| Secret-scan pre-commit hook | ⬜ | Phase 1 — `detect-secrets` |
| pydantic-settings `Settings` for all config | ⬜ | Phase 2 |
| JWT (HS256) with short-lived access + refresh rotation | ⬜ | Phase 2 |
| bcrypt password hashing | ⬜ | Phase 2 |
| CORS allowlist (no `*`) | ⬜ | Phase 2 |
| Rate limiting (Redis sliding window) on auth + AI endpoints | ⬜ | Phase 2 |
| Audit log writes only `sha256(input)` | ⬜ | Phase 2 |
| Tenant filter (`user_id`/`org_id`) in every repository | ⬜ | Phase 2 |
| Tenant filter in every Chroma `where=` | ⬜ | Phase 3 |
| Input sanitization (Layer 1) | ⬜ | Phase 4 |
| Hardened SYSTEM_PROMPT + `<document>` delimiters (Layer 2) | ⬜ | Phase 4 |
| Output filter for prompt-leak detection (Layer 3) | ⬜ | Phase 4 |
| `with_structured_output(SummarySchema)` final stage (Layer 4) | ⬜ | Phase 4 |
| ZDR headers (`X-OpenAI-No-Store`, `anthropic-no-store`) | ⬜ | Phase 4 |
| PII detect-and-warn on ingest | ⬜ | Phase 3 |
| Budget pre-flight (`MAX_TOKENS_PER_REQUEST=12000`, daily USD ceiling) | ⬜ | Phase 2/4 |
| `MAX_DOC_BYTES=50 MB`; `MAX_CHUNKS_PER_DOC=2000` | ⬜ | Phase 3 |
| SSRF allowlist on URL loader | ⬜ | Phase 3 |
| Non-root user in all Dockerfiles | ✅ | Phase 1 |
| CSP / HSTS / X-Frame-Options / X-Content-Type-Options headers | ⬜ | Phase 6 |
| Trivy + pip-audit in CI; block on HIGH/CRITICAL | ⬜ | Phase 6 |
| Cross-tenant integration test passes | ⬜ | Phase 6 |
| 20-prompt red-team injection fixture passes | ⬜ | Phase 6 |
| 12-week retention purge wired (Sunday 02:00 UTC) | ⬜ | Phase 2/3 |

## §8 OWASP-LLM Top 10 mapping

| Threat | Status | Mitigation |
|--------|:------:|-----------|
| LLM01 Prompt Injection (direct + indirect) | ⬜ | 4-layer defense; `<document>` delimiters; structured output |
| LLM02 Insecure Output Handling | ⬜ | `with_structured_output`; output filter; never `eval()` model output |
| LLM03 Training Data Poisoning | n/a | No fine-tuning in V1 |
| LLM04 Model DoS | ⬜ | Budget pre-flight, rate limit, `MAX_CHUNKS_PER_DOC` |
| LLM05 Supply-Chain | ⬜ | Pinned deps; Trivy + pip-audit |
| LLM06 Sensitive Info Disclosure | ⬜ | PII detect-and-warn; ZDR headers; audit hashes input only |
| LLM07 Insecure Plugin Design | n/a | No tools/plugins in V1 |
| LLM08 Excessive Agency | n/a | No agents in V1 |
| LLM09 Overreliance | ⬜ | Faithfulness flag in UI |
| LLM10 Model Theft | n/a | Commercial APIs only |

## Security review cadence

- Every PR: lint, typecheck, unit tests, Trivy, detect-secrets.
- Every release: full §7 checklist re-validated; eval dataset re-run.
- Monthly: dependency upgrade pass.
