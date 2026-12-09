from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.enums import DatasetStatus, SourceType


class ColumnProfile(BaseModel):
    name: str
    dtype: str
    null_count: int
    null_pct: float


class DatasetSummary(BaseModel):
    id: UUID
    company_id: UUID
    source_id: UUID | None = None
    name: str
    department: str
    file_format: str
    raw_uri: str
    silver_uri: str | None = None
    gold_uri: str | None = None
    row_count: int
    column_count: int
    size_bytes: int
    quality_score: float | None = None
    schema_json: dict[str, Any] = Field(default_factory=dict)
    status: DatasetStatus
    is_simulated: bool
    created_at: datetime


class DatasetPreviewResponse(BaseModel):
    dataset_id: UUID
    name: str
    columns: list[ColumnProfile]
    rows: list[dict[str, Any]]
    total_rows: int


class DatasetProfileResponse(BaseModel):
    dataset_id: UUID
    name: str
    row_count: int
    column_count: int
    duplicate_rows: int
    quality_score: float | None
    columns: list[ColumnProfile]


class DataSourceCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    source_type: Literal["postgres", "rest_api", "kafka_stream"]
    sync_schedule: str | None = Field(default=None, max_length=64)
    config: dict[str, Any] = Field(default_factory=dict)


class DataSourceSummary(BaseModel):
    id: UUID
    company_id: UUID
    name: str
    source_type: SourceType
    sync_schedule: str | None = None
    is_active: bool
    last_synced_at: datetime | None = None
    masked_target: str
    created_at: datetime
