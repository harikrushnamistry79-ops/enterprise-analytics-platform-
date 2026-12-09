from __future__ import annotations

import uuid
from types import SimpleNamespace

import httpx
import pytest
from fastapi import HTTPException

from app.api.deps import AuthenticatedContext, require_permissions
from app.main import app


def test_platform_admin_vs_tenant_admin_rbac_separation() -> None:
    tenant_admin_ctx = AuthenticatedContext(
        user=SimpleNamespace(id=uuid.uuid4(), email="admin@acme.com"),  # type: ignore[arg-type]
        company=SimpleNamespace(id=uuid.uuid4(), name="Acme"),  # type: ignore[arg-type]
        role_name="admin",
        permissions={"user:manage", "admin:audit", "company:manage"},
    )
    super_admin_ctx = AuthenticatedContext(
        user=SimpleNamespace(id=uuid.uuid4(), email="super@datapulse.local"),  # type: ignore[arg-type]
        company=SimpleNamespace(id=uuid.uuid4(), name="Platform"),  # type: ignore[arg-type]
        role_name="super_admin",
        permissions={"user:manage", "admin:audit", "admin:platform"},
    )

    audit_guard = require_permissions("admin:audit")
    platform_guard = require_permissions("admin:platform")

    # Tenant admin can view own audit logs but NEVER access cross-tenant platform routes
    assert audit_guard(tenant_admin_ctx) is tenant_admin_ctx
    with pytest.raises(HTTPException) as exc:
        platform_guard(tenant_admin_ctx)
    assert exc.value.status_code == 403

    # SuperAdmin passes both
    assert platform_guard(super_admin_ctx) is super_admin_ctx


@pytest.mark.asyncio
async def test_admin_endpoints_require_authentication() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        for path in (
            "/api/v1/admin/overview",
            "/api/v1/admin/companies",
            "/api/v1/admin/audit-logs",
            "/api/v1/admin/roles",
        ):
            res = await client.get(path)
            assert res.status_code == 401
