from __future__ import annotations

import httpx
import pytest
from fastapi import HTTPException

from app.main import app
from app.services.ai_assistant.sql_guard import validate_readonly_sql


def test_sql_guard_allows_safe_analytics_queries_and_caps_limit() -> None:
    safe = validate_readonly_sql("SELECT name, row_count, quality_score FROM datasets")
    assert "SELECT" in safe.upper()
    assert "LIMIT 200" in safe.upper()

    capped = validate_readonly_sql("SELECT name FROM datasets LIMIT 99999")
    assert "LIMIT 200" in capped.upper()

    cte_safe = validate_readonly_sql(
        "WITH ds AS (SELECT department, row_count FROM datasets) SELECT department, SUM(row_count) FROM ds GROUP BY department"
    )
    assert "WITH" in cte_safe.upper()


@pytest.mark.parametrize(
    "malicious_sql",
    [
        "DROP TABLE datasets;",
        "DELETE FROM datasets WHERE 1=1;",
        "UPDATE ml_models SET is_active = false;",
        "SELECT name FROM datasets; DROP TABLE users;",
        "SELECT email, password_hash FROM users;",
        "SELECT encrypted_config FROM data_sources;",
        "SELECT * FROM audit_logs;",
        "SELECT * FROM information_schema.tables;",
        "SELECT * FROM pg_catalog.pg_tables;",
        "SELECT pg_sleep(10);",
        "SELECT set_config('app.bypass_rls', 'on', true);",
        "SELECT current_setting('app.current_company_id');",
    ],
)
def test_sql_guard_blocks_unsafe_or_forbidden_queries(malicious_sql: str) -> None:
    with pytest.raises(HTTPException) as exc:
        validate_readonly_sql(malicious_sql)
    assert exc.value.status_code in (400, 403)


@pytest.mark.asyncio
async def test_assistant_endpoints_require_authentication() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        res = await client.post("/api/v1/assistant/query", json={"question": "Show total sales"})
        assert res.status_code == 401
