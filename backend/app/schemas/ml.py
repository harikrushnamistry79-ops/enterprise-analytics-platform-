from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.enums import MLTaskType


class MLTrainRequest(BaseModel):
    dataset_id: UUID
    task_type: MLTaskType
    name: str | None = Field(default=None, min_length=2, max_length=160)
    target_column: str | None = None
    feature_columns: list[str] | None = None


class MLModelSummary(BaseModel):
    id: UUID
    company_id: UUID
    dataset_id: UUID | None = None
    name: str
    task_type: MLTaskType
    algorithm: str
    version: int
    artifact_uri: str
    metrics_json: dict[str, Any]
    feature_columns: list[str]
    is_active: bool
    created_at: datetime


class MLPredictRequest(BaseModel):
    records: list[dict[str, Any]] = Field(min_length=1, max_length=100)
    is_simulated: bool = False


class PredictionSummary(BaseModel):
    id: UUID
    model_id: UUID
    input_summary: dict[str, Any]
    prediction_output: dict[str, Any]
    confidence_score: float | None = None
    is_simulated: bool
    created_at: datetime
