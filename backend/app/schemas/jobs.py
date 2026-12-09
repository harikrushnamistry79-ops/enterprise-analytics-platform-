from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from app.models.enums import JobStatus, JobType


class JobTriggerRequest(BaseModel):
    missing_strategy: Literal["auto", "drop", "keep"] = "auto"
    deduplicate: bool = True
    run_inline: bool = False


class ProcessingJobSummary(BaseModel):
    id: UUID
    company_id: UUID
    dataset_id: UUID | None = None
    dataset_name: str | None = None
    job_type: JobType
    engine: str
    status: JobStatus
    records_in: int
    records_out: int
    records_dropped: int
    duration_ms: int | None = None
    celery_task_id: str | None = None
    error_message: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime
