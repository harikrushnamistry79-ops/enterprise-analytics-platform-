from __future__ import annotations

import uuid
from types import SimpleNamespace

import httpx
import pytest

from app.api.deps import AuthenticatedContext, get_current_context
from app.main import app


def _make_context(role_name: str, perms: set[str]) -> AuthenticatedContext:
    cid = uuid.uuid4()
    uid = uuid.uuid4()
    return AuthenticatedContext(
        user=SimpleNamespace(
            id=uid,
            company_id=cid,
            email=f"{role_name}@contract.test",
            full_name=f"Contract {role_name}",
            department="Data",
            is_verified=True,
            is_active=True,
            last_login_at=None,
        ),  # type: ignore[arg-type]
        company=SimpleNamespace(id=cid, name="Contract Corp"),  # type: ignore[arg-type]
        role_name=role_name,
        permissions=perms,
    )


@pytest.mark.asyncio
async def test_rbac_endpoint_matrix_with_mocked_context() -> None:
    """
    Contract test verifying RBAC permission enforcement across endpoints
    using mocked AuthenticatedContext overrides (no live DB required).
    """
    employee_ctx = _make_context(
        "employee",
        {"dataset:read", "analytics:read", "ml:read", "stream:read", "report:read"},
    )
    app.dependency_overrides[get_current_context] = lambda: employee_ctx
    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            # Auth /me succeeds for Employee
            me_res = await client.get("/api/v1/auth/me")
            assert me_res.status_code == 200
            assert me_res.json()["data"]["role"] == "employee"

            # Privileged actions must return 403 for Employee
            for method, path in (
                ("POST", "/api/v1/ingest/events"),
                ("POST", f"/api/v1/jobs/trigger/{uuid.uuid4()}"),
                ("POST", "/api/v1/ml/train"),
                ("POST", "/api/v1/assistant/query"),
                ("POST", "/api/v1/reports/generate"),
                ("GET", "/api/v1/users"),
                ("GET", "/api/v1/admin/overview"),
                ("GET", "/api/v1/admin/audit-logs"),
            ):
                res = await client.request(method, path, json={})
                assert res.status_code == 403, f"Expected 403 for {method} {path}, got {res.status_code}"
    finally:
        app.dependency_overrides.clear()
