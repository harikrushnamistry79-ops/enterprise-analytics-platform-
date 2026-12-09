from __future__ import annotations

from typing import Any
from uuid import UUID

import sqlglot
from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlglot import exp

from app.core.config import settings

ALLOWED_ANALYTICS_TABLES = frozenset(
    {
        "companies",
        "datasets",
        "processing_jobs",
        "analytics_results",
        "ml_models",
        "predictions",
    }
)

BLOCKED_FUNCTIONS = frozenset(
    {
        "pg_sleep",
        "pg_read_file",
        "pg_read_binary_file",
        "pg_ls_dir",
        "dblink",
        "dblink_exec",
        "lo_import",
        "lo_export",
        "set_config",
        "current_setting",
        "query_to_xml",
        "pg_terminate_backend",
        "pg_cancel_backend",
    }
)

FORBIDDEN_NODES = (
    exp.Insert,
    exp.Update,
    exp.Delete,
    exp.Drop,
    exp.Create,
    exp.Alter,
    exp.Command,
    exp.Set,
)

MAX_ROW_LIMIT = 200

readonly_engine = create_async_engine(
    settings.effective_readonly_database_url,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=5,
)


def validate_readonly_sql(raw_sql: str) -> str:
    """
    Parse and validate SQL via sqlglot AST before execution.
    Permits ONLY single SELECT statements referencing allowlisted analytics tables.
    """
    cleaned = raw_sql.strip().rstrip(";").strip()
    if not cleaned:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="SQL query is empty.")

    try:
        statements = sqlglot.parse(cleaned, read="postgres")
    except sqlglot.errors.ParseError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid SQL syntax rejected by security guard: {exc}",
        ) from exc

    if len(statements) != 1 or statements[0] is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only a single SELECT statement is permitted.",
        )

    root = statements[0]
    if not isinstance(root, exp.Select):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only read-only SELECT queries are permitted.",
        )

    cte_names = {
        cte.alias_or_name.lower()
        for cte in root.find_all(exp.CTE)
        if cte.alias_or_name
    }

    for node in root.walk():
        if isinstance(node, FORBIDDEN_NODES):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Forbidden SQL operation '{type(node).__name__}' rejected.",
            )

        if isinstance(node, exp.Table):
            schema_name = (node.db or "").lower()
            table_name = (node.name or "").lower()
            if schema_name and schema_name != "public":
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Access to schema '{schema_name}' is prohibited.",
                )
            if table_name not in ALLOWED_ANALYTICS_TABLES and table_name not in cte_names:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Table '{table_name}' is not accessible to the AI BI Assistant.",
                )

        if isinstance(node, (exp.Func, exp.Anonymous)):
            func_name = (
                node.sql_name().lower()
                if isinstance(node, exp.Func)
                else str(node.this).lower()
            )
            if func_name in BLOCKED_FUNCTIONS:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"SQL function '{func_name}' is prohibited.",
                )

    # Enforce safe row cap
    limit_expr = root.args.get("limit")
    if limit_expr is None:
        root = root.limit(MAX_ROW_LIMIT)
    else:
        try:
            current_limit = int(limit_expr.expression.this)
            if current_limit > MAX_ROW_LIMIT or current_limit <= 0:
                root = root.limit(MAX_ROW_LIMIT)
        except Exception:
            root = root.limit(MAX_ROW_LIMIT)

    return root.sql(dialect="postgres")


async def execute_safe_readonly_sql(company_id: UUID, sql_query: str) -> list[dict[str, Any]]:
    """Execute AST-validated SQL under the read-only role and tenant RLS policy."""
    safe_sql = validate_readonly_sql(sql_query)
    cid = str(UUID(str(company_id)))

    async with readonly_engine.connect() as conn:
        async with conn.begin():
            await conn.execute(text("SET LOCAL statement_timeout = '4000'"))
            await conn.execute(
                text("SELECT set_config('app.current_company_id', :cid, true)"),
                {"cid": cid},
            )
            result = await conn.execute(text(safe_sql))
            rows = [dict(row._mapping) for row in result.fetchall()]
    return rows
