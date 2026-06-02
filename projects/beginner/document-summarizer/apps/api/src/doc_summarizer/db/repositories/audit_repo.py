"""Audit log repository."""

from __future__ import annotations

import hashlib
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from doc_summarizer.db.models import AuditLog


def hash_input(data: str | bytes) -> str:
    """Per SecurityBestPractices §6: only the SHA-256 of input is logged."""
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


class AuditRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def log(
        self,
        *,
        user_id: uuid.UUID | None,
        organization_id: uuid.UUID | None,
        action: str,
        resource_id: str | None = None,
        ip: str | None = None,
        input_hash: str | None = None,
        output_len: int | None = None,
        model: str | None = None,
        tokens_in: int | None = None,
        tokens_out: int | None = None,
        cost_usd: float | None = None,
        status_code: int | None = None,
    ) -> AuditLog:
        entry = AuditLog(
            user_id=user_id,
            organization_id=organization_id,
            action=action,
            resource_id=resource_id,
            ip=ip,
            input_hash=input_hash,
            output_len=output_len,
            model=model,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            cost_usd=cost_usd,
            status_code=status_code,
        )
        self.session.add(entry)
        await self.session.flush()
        return entry
