from __future__ import annotations

from datetime import timedelta

import httpx
import pytest
from fastapi import HTTPException

from app.core.database import tenant_rls_session
from app.core.security import create_access_token, create_refresh_token
from app.main import app
from app.services.ai_assistant.sql_guard import validate_readonly_sql
from app.services.ingestion.validator import sanitize_filename


@pytest.mark.asyncio
async def test_security_headers_and_auth_no_store() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        ind_res = await client.get("/api/v1/companies/industries")
        assert ind_res.headers.get("X-Content-Type-Options") == "nosniff"
        assert ind_res.headers.get("X-Frame-Options") == "DENY"
        assert ind_res.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"

        auth_res = await client.get("/api/v1/auth/me")
        assert auth_res.status_code == 401
        assert auth_res.headers.get("Cache-Control") == "no-store"


@pytest.mark.asyncio
async def test_jwt_tampering_expiry_and_refresh_token_misuse_blocked() -> None:
    access = create_access_token("user-1", "comp-1", "admin")
    tampered = access[:-4] + "ABCD"
    expired = create_access_token("user-1", "comp-1", "admin", expires_delta=timedelta(minutes=-5))
    refresh = create_refresh_token("user-1", "comp-1")

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        for bad_token in (tampered, expired, refresh):
            res = await client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {bad_token}"},
            )
            assert res.status_code == 401


@pytest.mark.asyncio
async def test_tenant_rls_session_rejects_non_uuid_sqli() -> None:
    with pytest.raises(ValueError):
        async with tenant_rls_session("'; DROP TABLE users; --"):  # type: ignore[arg-type]
            pass


@pytest.mark.parametrize(
    "attack_sql",
    [
        "SELECT name FROM datasets UNION SELECT password_hash FROM users",
        "/* stealth */ DROP TABLE ml_models",
        "SELECT * FROM pg_shadow",
        "COPY datasets TO '/tmp/leak.csv'",
    ],
)
def test_ai_sql_firewall_blocks_advanced_injections(attack_sql: str) -> None:
    with pytest.raises(HTTPException) as exc:
        validate_readonly_sql(attack_sql)
    assert exc.value.status_code in (400, 403)


def test_upload_filename_path_traversal_neutralized() -> None:
    assert sanitize_filename("..\\..\\Windows\\System32\\cmd.exe") == "cmd.exe"
    assert sanitize_filename("../../../../etc/shadow") == "shadow"
