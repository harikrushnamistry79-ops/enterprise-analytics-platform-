from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.enums import CompanyStatus, IndustryType


class IndustryTemplateItem(BaseModel):
    id: IndustryType
    label: str
    default_kpis: list[str]
    recommended_ml_tasks: list[str]


class CompanySummary(BaseModel):
    id: UUID
    name: str
    slug: str
    industry: IndustryType
    plan_id: UUID
    status: CompanyStatus
    settings_json: dict[str, Any]
    created_at: datetime


class CompanyOnboardRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    industry: IndustryType
    currency: str = Field(default="USD", min_length=3, max_length=10)
    timezone: str = Field(default="UTC", min_length=2, max_length=64)
    departments: list[str] = Field(default_factory=lambda: ["Sales", "Operations", "Finance"])


class CompanyUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    industry: IndustryType | None = None
    settings_json: dict[str, Any] | None = None
