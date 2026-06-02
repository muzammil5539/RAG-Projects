# Security Policy

## Reporting a vulnerability

Email the maintainers with a description and reproduction steps. Do **not** open a public GitHub issue.

We aim to acknowledge within 48 hours and patch high-severity issues within 7 days.

## Supported versions

V1 (`main` branch) is the only supported version during the Phase-1 development window.

## Hardening reference

See `docs/security.md` for the full §7 pre-launch checklist and OWASP-LLM Top 10 mapping. All items are release blockers.

## Right to be forgotten

Until admin tooling lands in Phase 6, request data deletion by emailing the maintainers with the account email. Automated retention purges all user data after **12 weeks** (see `docs/data-retention.md`).
