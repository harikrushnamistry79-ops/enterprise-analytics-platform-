from __future__ import annotations

import asyncio
import csv
import io
import ipaddress
import json
from typing import Any
from urllib.parse import urlparse

import httpx
import psycopg
from fastapi import HTTPException, status
from psycopg import sql

BLOCKED_HOSTS = {"localhost", "metadata.google.internal"}


def validate_external_url(raw_url: str) -> str:
    """Validate HTTP(S) connector URL and block cloud metadata / loopback SSRF targets."""
    parsed = urlparse(raw_url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Connector URL must use http:// or https:// with a valid hostname.",
        )

    host = parsed.hostname.lower()
    if host in BLOCKED_HOSTS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Blocked external host '{host}'.",
        )

    try:
        ip = ipaddress.ip_address(host)
        if ip.is_link_local or ip.is_loopback or ip.is_unspecified:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Blocked non-routable IP target '{host}'.",
            )
    except ValueError:
        # Hostname rather than literal IP; allowed unless listed in BLOCKED_HOSTS
        pass

    return raw_url.strip()


def _pull_postgres_sync(config: dict[str, Any], row_limit: int = 100_000) -> bytes:
    host = str(config["host"])
    port = int(config.get("port", 5432))
    dbname = str(config["database"])
    user = str(config["username"])
    password = str(config["password"])
    schema_name = str(config.get("schema", "public"))
    table_name = str(config["table"])

    conn = psycopg.connect(
        host=host,
        port=port,
        dbname=dbname,
        user=user,
        password=password,
        connect_timeout=5,
        options="-c default_transaction_read_only=on -c statement_timeout=15000",
    )
    try:
        with conn.cursor() as cur:
            query = sql.SQL("SELECT * FROM {}.{} LIMIT %s").format(
                sql.Identifier(schema_name),
                sql.Identifier(table_name),
            )
            cur.execute(query, (row_limit,))
            headers = [desc.name for desc in cur.description or ()]
            rows = cur.fetchall()
    finally:
        conn.close()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)
    writer.writerows(rows)
    return buf.getvalue().encode("utf-8")


async def pull_postgres_snapshot(config: dict[str, Any]) -> tuple[bytes, str]:
    try:
        csv_bytes = await asyncio.to_thread(_pull_postgres_sync, config)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"External PostgreSQL sync failed: {exc}",
        ) from exc
    return csv_bytes, "CSV"


async def pull_rest_api_snapshot(config: dict[str, Any]) -> tuple[bytes, str]:
    url = validate_external_url(str(config["url"]))
    headers: dict[str, str] = {"Accept": "application/json"}
    if config.get("bearer_token"):
        headers["Authorization"] = f"Bearer {config['bearer_token']}"
    elif config.get("api_key_header") and config.get("api_key_value"):
        headers[str(config["api_key_header"])] = str(config["api_key_value"])

    try:
        async with httpx.AsyncClient(timeout=15.0, follow_redirects=False) as client:
            resp = await client.get(url, headers=headers)
            resp.raise_for_status()
            payload = resp.json()
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"External REST API sync failed: {exc}",
        ) from exc

    return json.dumps(payload).encode("utf-8"), "JSON"
