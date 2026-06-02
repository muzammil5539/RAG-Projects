"""Audit middleware helper.

Writes one AuditLog row per AI-touching request via AuditRepository.
Raw input text is NEVER stored — only sha256(input) (SecurityBestPractices §6).
Call `write_audit_log` from routers after any LLM interaction.
"""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from doc_summarizer.db.repositories.audit_repo import AuditRepository, hash_input


async def write_audit_log(
    session: AsyncSession,
    *,
    user_id: uuid.UUID | None,
    organization_id: uuid.UUID | None = None,
    action: str,
    resource_id: str | None = None,
    ip: str | None = None,
    raw_input: str | None = None,
    output_len: int | None = None,
    model: str | None = None,
    tokens_in: int | None = None,
    tokens_out: int | None = None,
    cost_usd: float | None = None,
    status_code: int | None = None,
) -> None:
    await AuditRepository(session).log(
        user_id=user_id,
        organization_id=organization_id,
        action=action,
        resource_id=resource_id,
        ip=ip,
        input_hash=hash_input(raw_input) if raw_input is not None else None,
        output_len=output_len,
        model=model,
        tokens_in=tokens_in,
        tokens_out=tokens_out,
        cost_usd=cost_usd,
        status_code=status_code,
    )
