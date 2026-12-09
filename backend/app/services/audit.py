from __future__ import annotations

import uuid
from typing import Any

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuditLog


async def record_audit_log(
    session: AsyncSession,
    *,
    action: str,
    resource_type: str,
    company_id: uuid.UUID | None = None,
    user_id: uuid.UUID | None = None,
    resource_id: str | None = None,
    details: dict[str, Any] | None = None,
    request: Request | None = None,
) -> AuditLog:
    """Append an immutable security/operational event to audit_logs."""
    ip_address = request.client.host if request and request.client else None
    user_agent = request.headers.get("user-agent", "")[:255] if request else None

    entry = AuditLog(
        company_id=company_id,
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        ip_address=ip_address,
        user_agent=user_agent,
        details_json=details or {},
    )
    session.add(entry)
    await session.flush()
    return entry
