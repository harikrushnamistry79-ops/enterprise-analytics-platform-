from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.enums import CompanyStatus, IndustryType, JobStatus, JobType


class PlatformOverviewResponse(BaseModel):
    total_companies: int
    active_companies: int
    total_users: int
    total_datasets: int
    total_storage_bytes: int
    active_jobs: int
    total_ml_models: int
    total_audit_logs: int


class SubscriptionPlanItem(BaseModel):
    id: UUID
    name: str
    description: str
    max_storage_mb: int
    max_rows_per_dataset: int
    max_users: int
    streaming_enabled: bool
    ai_queries_per_day: int
    price_monthly: float
    is_active: bool


class SubscriptionPlanUpdateRequest(BaseModel):
    max_storage_mb: int | None = Field(default=None, ge=100)
    max_rows_per_dataset: int | None = Field(default=None, ge=1000)
    max_users: int | None = Field(default=None, ge=1)
    streaming_enabled: bool | None = None
    ai_queries_per_day: int | None = Field(default=None, ge=0)
    price_monthly: float | None = Field(default=None, ge=0.0)


class AdminCompanyItem(BaseModel):
    id: UUID
    name: str
    slug: str
    industry: IndustryType
    plan_id: UUID
    plan_name: str
    status: CompanyStatus
    user_count: int
    dataset_count: int
    storage_bytes: int
    created_at: datetime


class AdminCompanyUpdateRequest(BaseModel):
    plan_id: UUID | None = None
    status: CompanyStatus | None = None


class AdminJobItem(BaseModel):
    id: UUID
    company_id: UUID
    company_name: str
    dataset_name: str | None = None
    job_type: JobType
    engine: str
    status: JobStatus
    records_in: int
    records_out: int
    duration_ms: int | None = None
    created_at: datetime


class AdminDatasetItem(BaseModel):
    id: UUID
    company_id: UUID
    company_name: str
    name: str
    department: str
    file_format: str
    row_count: int
    size_bytes: int
    quality_score: float | None = None
    status: str
    created_at: datetime


class AuditLogSummary(BaseModel):
    id: UUID
    company_id: UUID | None = None
    company_name: str | None = None
    actor_email: str | None = None
    action: str
    resource_type: str
    resource_id: str | None = None
    ip_address: str | None = None
    details_json: dict[str, Any]
    created_at: datetime


class PermissionItem(BaseModel):
    id: UUID
    code: str
    resource: str
    action: str
    description: str


class RoleWithPermissionsItem(BaseModel):
    id: UUID
    name: str
    description: str
    is_system: bool
    permission_codes: list[str]


class RolePermissionsUpdateRequest(BaseModel):
    permission_codes: list[str] = Field(min_length=1)
