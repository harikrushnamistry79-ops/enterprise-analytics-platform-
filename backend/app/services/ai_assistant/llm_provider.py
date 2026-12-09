from __future__ import annotations

import logging
import re

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

SCHEMA_CONTEXT = """
Allowed read-only PostgreSQL tables (tenant-isolated via Row-Level Security):
- datasets (id, name, department, file_format, row_count, column_count, quality_score, status, is_simulated, created_at)
- processing_jobs (id, dataset_id, job_type, engine, status, records_in, records_out, records_dropped, duration_ms, created_at)
- analytics_results (id, dataset_id, analysis_type, metrics_json, created_at)
- ml_models (id, name, task_type, algorithm, version, metrics_json, is_active, created_at)
- predictions (id, model_id, dataset_id, prediction_output, confidence_score, is_simulated, created_at)
Rules: Output ONLY a single PostgreSQL SELECT statement without markdown fences. Never reference users, data_sources, or audit_logs.
"""


def _extract_sql_from_llm(raw_text: str) -> str | None:
    cleaned = raw_text.strip()
    fence_match = re.search(r"```(?:sql)?\s*(.*?)```", cleaned, flags=re.IGNORECASE | re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    if "select" not in cleaned.lower():
        return None
    return cleaned


async def generate_sql_with_llm(question: str) -> tuple[str | None, str]:
    """
    Attempt NL-to-SQL translation via local Ollama or configured OpenAI-compatible API.
    Returns (sql_or_none, provider_name). Falls back cleanly if no LLM daemon is running.
    """
    prompt = f"{SCHEMA_CONTEXT}\nUser question: {question}\nSQL:"
    provider = settings.LLM_PROVIDER.lower().strip()

    if provider == "ollama":
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.post(
                    f"{settings.OLLAMA_BASE_URL.rstrip('/')}/api/generate",
                    json={"model": settings.OLLAMA_MODEL, "prompt": prompt, "stream": False},
                )
                resp.raise_for_status()
                raw = str(resp.json().get("response", ""))
                return _extract_sql_from_llm(raw), f"ollama:{settings.OLLAMA_MODEL}"
        except Exception as exc:
            logger.debug("Ollama unavailable, using analytical planner (%s)", type(exc).__name__)
            return None, "analytical_planner"

    if provider == "openai_compatible" and settings.LLM_API_KEY:
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={"Authorization": f"Bearer {settings.LLM_API_KEY}"},
                    json={
                        "model": "gpt-4o-mini",
                        "messages": [{"role": "user", "content": prompt}],
                        "temperature": 0,
                    },
                )
                resp.raise_for_status()
                raw = str(resp.json()["choices"][0]["message"]["content"])
                return _extract_sql_from_llm(raw), "openai_compatible"
        except Exception as exc:
            logger.debug("External LLM API unavailable (%s)", type(exc).__name__)
            return None, "analytical_planner"

    return None, "analytical_planner"
