from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field

from app.models.enums import ReportFormat, ReportType


class ReportCreateRequest(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    report_type: ReportType = ReportType.ADHOC
    format: ReportFormat = ReportFormat.PDF
    cron_expression: str | None = Field(default=None, max_length=64)
    recipient_emails: list[EmailStr] = Field(default_factory=list)
    run_now: bool = True


class ReportSummary(BaseModel):
    id: UUID
    company_id: UUID
    title: str
    report_type: ReportType
    format: ReportFormat
    cron_expression: str | None = None
    recipient_emails: list[str]
    artifact_uri: str | None = None
    status: str
    last_run_at: datetime | None = None
    next_run_at: datetime | None = None
    created_at: datetime
