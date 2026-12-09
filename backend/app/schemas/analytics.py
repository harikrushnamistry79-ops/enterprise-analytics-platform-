from __future__ import annotations

from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class DashboardKPIs(BaseModel):
    total_records_processed: int
    total_datasets: int
    active_processing_jobs: int
    processing_speed_rows_per_sec: float
    data_quality_score: float
    business_revenue: float


class DashboardResponse(BaseModel):
    kpis: DashboardKPIs
    revenue_trend: list[dict[str, Any]]
    customer_growth: list[dict[str, Any]]
    system_performance: list[dict[str, Any]]
    ml_models: list[dict[str, Any]]
    recent_alerts: list[dict[str, Any]]
    cached: bool = False


class DescriptiveAnalyticsResponse(BaseModel):
    dataset_id: UUID
    dataset_name: str
    row_count: int
    column_count: int
    numeric_stats: dict[str, dict[str, float]]
    categorical_top: dict[str, list[dict[str, Any]]]


class DiagnosticAnalyticsResponse(BaseModel):
    dataset_id: UUID
    dataset_name: str
    outlier_summary: list[dict[str, Any]]
    null_hotspots: list[dict[str, Any]]
    drivers: list[str]


class CorrelationAnalyticsResponse(BaseModel):
    dataset_id: UUID
    dataset_name: str
    columns: list[str]
    matrix: list[list[float]]
    top_pairs: list[dict[str, Any]]
    scatter_points: list[dict[str, Any]]
    x_label: str | None = None
    y_label: str | None = None


class TrendPredictiveResponse(BaseModel):
    dataset_id: UUID
    dataset_name: str
    date_column: str | None
    metric_column: str | None
    historical_and_forecast: list[dict[str, Any]]
    slope_per_period: float


class ComparativePrescriptiveResponse(BaseModel):
    dataset_id: UUID
    dataset_name: str
    group_column: str | None
    metric_column: str | None
    groups: list[dict[str, Any]]
    recommendations: list[dict[str, str]] = Field(default_factory=list)
