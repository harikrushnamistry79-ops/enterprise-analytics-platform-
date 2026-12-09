from __future__ import annotations

import uuid
from types import SimpleNamespace

import httpx
import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.api.deps import AuthenticatedContext, require_permissions, require_roles
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    generate_opaque_token,
    hash_opaque_token,
)
from app.main import app
from app.schemas.auth import RegisterRequest
from app.schemas.user import UserInviteRequest


def test_register_password_strength_validation() -> None:
    with pytest.raises(ValidationError):
        RegisterRequest(
            full_name="Test User",
            email="test@example.com",
            password="weak",
            company_name="Acme Corp",
        )

    valid = RegisterRequest(
        full_name="Test User",
        email="test@example.com",
        password="StrongPassword1",
        company_name="Acme Corp",
    )
    assert valid.company_name == "Acme Corp"


def test_invite_blocks_super_admin_escalation() -> None:
    with pytest.raises(ValidationError):
        UserInviteRequest(
            email="attacker@example.com",
            full_name="Attacker",
            role="super_admin",  # type: ignore[arg-type]
        )


def test_opaque_tokens_and_jwt_jti_claims() -> None:
    raw = generate_opaque_token()
    assert len(raw) >= 32
    assert hash_opaque_token(raw) == hash_opaque_token(raw)
    assert hash_opaque_token(raw) != raw

    access = create_access_token(subject="user-1", company_id="comp-1", role="analyst")
    refresh = create_refresh_token(subject="user-1", company_id="comp-1")

    decoded_access = decode_token(access)
    decoded_refresh = decode_token(refresh)

    assert decoded_access["type"] == "access"
    assert decoded_refresh["type"] == "refresh"
    assert decoded_access["jti"] != decoded_refresh["jti"]


def test_rbac_permission_and_role_guards() -> None:
    analyst_ctx = AuthenticatedContext(
        user=SimpleNamespace(id=uuid.uuid4(), email="analyst@acme.com"),  # type: ignore[arg-type]
        company=SimpleNamespace(id=uuid.uuid4(), name="Acme"),  # type: ignore[arg-type]
        role_name="analyst",
        permissions={"dataset:read", "dataset:upload", "ml:train"},
    )

    perm_check = require_permissions("dataset:upload", "ml:train")
    assert perm_check(analyst_ctx) is analyst_ctx

    denied_perm = require_permissions("user:manage")
    with pytest.raises(HTTPException) as exc_info:
        denied_perm(analyst_ctx)
    assert exc_info.value.status_code == 403

    role_check = require_roles("admin", "manager")
    with pytest.raises(HTTPException) as role_exc:
        role_check(analyst_ctx)
    assert role_exc.value.status_code == 403


@pytest.mark.asyncio
async def test_public_industries_and_protected_auth_envelope() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        ind_res = await client.get("/api/v1/companies/industries")
        assert ind_res.status_code == 200
        body = ind_res.json()
        assert body["success"] is True
        assert len(body["data"]) == 8

        me_res = await client.get("/api/v1/auth/me")
        assert me_res.status_code == 401
        err_body = me_res.json()
        assert err_body["success"] is False
        assert err_body["error"]["code"] == "HTTP_401"
