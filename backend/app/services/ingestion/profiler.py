from __future__ import annotations

import io
import json
import math
from dataclasses import dataclass
from typing import Any

import pandas as pd
from fastapi import HTTPException, status


@dataclass
class DatasetProfileResult:
    row_count: int
    column_count: int
    duplicate_rows: int
    quality_score: float
    columns: list[dict[str, Any]]
    preview_rows: list[dict[str, Any]]
    raw_records_sample: list[dict[str, Any]]


def _json_safe_value(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    if pd.isna(value):
        return None
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if hasattr(value, "item"):
        return value.item()
    return value


def _df_to_safe_records(df: pd.DataFrame, limit: int) -> list[dict[str, Any]]:
    subset = df.head(limit)
    records = subset.to_dict(orient="records")
    return [
        {str(k): _json_safe_value(v) for k, v in row.items()}
        for row in records
    ]


def _load_dataframe(content: bytes, file_format: str) -> pd.DataFrame:
    fmt = file_format.upper()
    if fmt == "CSV":
        try:
            return pd.read_csv(io.BytesIO(content))
        except UnicodeDecodeError:
            return pd.read_csv(io.BytesIO(content), encoding="latin-1")

    if fmt == "XLSX":
        return pd.read_excel(io.BytesIO(content), engine="openpyxl")

    if fmt == "JSON":
        text = content.decode("utf-8-sig")
        try:
            parsed = json.loads(text)
            if isinstance(parsed, list):
                return pd.json_normalize(parsed)
            if isinstance(parsed, dict):
                for key in ("records", "data", "items", "rows"):
                    if isinstance(parsed.get(key), list):
                        return pd.json_normalize(parsed[key])
                return pd.json_normalize([parsed])
        except json.JSONDecodeError:
            # Fallback to NDJSON / JSON lines
            return pd.read_json(io.StringIO(text), lines=True)

    raise ValueError(f"Unsupported format for profiling: {file_format}")


def profile_tabular_bytes(
    content: bytes,
    file_format: str,
    preview_limit: int = 100,
) -> DatasetProfileResult:
    """Parse uploaded dataset and compute schema, nulls, duplicates, quality score, and preview."""
    try:
        df = _load_dataframe(content, file_format)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to parse {file_format} dataset: {exc}",
        ) from exc

    row_count = int(len(df))
    column_count = int(len(df.columns))
    if row_count == 0 or column_count == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Dataset contains no rows or columns after parsing.",
        )

    columns: list[dict[str, Any]] = []
    total_nulls = 0
    for col in df.columns:
        null_count = int(df[col].isna().sum())
        total_nulls += null_count
        null_pct = round((null_count / row_count) * 100, 2)
        columns.append(
            {
                "name": str(col),
                "dtype": str(df[col].dtype),
                "null_count": null_count,
                "null_pct": null_pct,
            }
        )

    duplicate_rows = int(df.duplicated().sum())
    total_cells = max(1, row_count * column_count)
    completeness = 1.0 - (total_nulls / total_cells)
    uniqueness = 1.0 - (duplicate_rows / row_count)
    quality_score = round((0.7 * completeness + 0.3 * uniqueness) * 100, 2)

    preview_rows = _df_to_safe_records(df, preview_limit)
    raw_records_sample = (
        _df_to_safe_records(df, min(1000, row_count))
        if file_format.upper() == "JSON"
        else []
    )

    return DatasetProfileResult(
        row_count=row_count,
        column_count=column_count,
        duplicate_rows=duplicate_rows,
        quality_score=quality_score,
        columns=columns,
        preview_rows=preview_rows,
        raw_records_sample=raw_records_sample,
    )
