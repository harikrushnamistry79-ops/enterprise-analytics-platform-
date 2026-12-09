from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import AuthenticatedContext, get_tenant_db, require_permissions
from app.models import Dataset, ProcessingJob
from app.models.enums import JobStatus, JobType
from app.schemas.common import APIResponse, PaginationMeta, ok
from app.schemas.jobs import JobTriggerRequest, ProcessingJobSummary
from app.services.audit import record_audit_log
from app.workers.celery_app import celery_app
from app.workers.spark_runner import execute_spark_batch_pipeline
from app.workers.tasks import run_spark_batch_task

router = APIRouter(prefix="/jobs", tags=["Processing Jobs"])


def _to_job_summary(job: ProcessingJob) -> ProcessingJobSummary:
    return ProcessingJobSummary(
        id=job.id,
        company_id=job.company_id,
        dataset_id=job.dataset_id,
        dataset_name=job.dataset.name if job.dataset else None,
        job_type=job.job_type,
        engine=job.engine,
        status=job.status,
        records_in=job.records_in,
        records_out=job.records_out,
        records_dropped=job.records_dropped,
        duration_ms=job.duration_ms,
        celery_task_id=job.celery_task_id,
        error_message=job.error_message,
        started_at=job.started_at,
        completed_at=job.completed_at,
        created_at=job.created_at,
    )


@router.get("", response_model=APIResponse[list[ProcessingJobSummary]])
async def list_jobs(
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=25, ge=1, le=100),
    status_filter: JobStatus | None = Query(default=None, alias="status"),
    job_type: JobType | None = Query(default=None),
    ctx: AuthenticatedContext = Depends(require_permissions("job:read")),
    db: AsyncSession = Depends(get_tenant_db),
) -> APIResponse[list[ProcessingJobSummary]]:
    conditions = [ProcessingJob.company_id == ctx.company.id]
    if status_filter:
        conditions.append(ProcessingJob.status == status_filter)
    if job_type:
        conditions.append(ProcessingJob.job_type == job_type)

    total = int(
        await db.scalar(select(func.count()).select_from(ProcessingJob).where(*conditions)) or 0
    )
    rows = (
        await db.scalars(
            select(ProcessingJob)
            .where(*conditions)
            .options(selectinload(ProcessingJob.dataset))
            .order_by(ProcessingJob.created_at.desc())
            .offset((page - 1) * limit)
            .limit(limit)
        )
    ).all()
    return ok(
        [_to_job_summary(j) for j in rows],
        meta=PaginationMeta(page=page, limit=limit, total=total),
    )


@router.get("/{job_id}", response_model=APIResponse[ProcessingJobSummary])
async def get_job(
    job_id: UUID,
    ctx: AuthenticatedContext = Depends(require_permissions("job:read")),
    db: AsyncSession = Depends(get_tenant_db),
) -> APIResponse[ProcessingJobSummary]:
    job = await db.scalar(
        select(ProcessingJob)
        .where(ProcessingJob.id == job_id, ProcessingJob.company_id == ctx.company.id)
        .options(selectinload(ProcessingJob.dataset))
    )
    if job is None:
        raise HTTPException(status_code=404, detail="Processing job not found.")
    return ok(_to_job_summary(job))


@router.post("/trigger/{dataset_id}", response_model=APIResponse[ProcessingJobSummary], status_code=202)
async def trigger_batch_job(
    dataset_id: UUID,
    request: Request,
    background_tasks: BackgroundTasks,
    payload: JobTriggerRequest = JobTriggerRequest(),
    ctx: AuthenticatedContext = Depends(require_permissions("job:trigger")),
    db: AsyncSession = Depends(get_tenant_db),
) -> APIResponse[ProcessingJobSummary]:
    dataset = await db.scalar(
        select(Dataset).where(Dataset.id == dataset_id, Dataset.company_id == ctx.company.id)
    )
    if dataset is None:
        raise HTTPException(status_code=404, detail="Dataset not found.")

    job = ProcessingJob(
        company_id=ctx.company.id,
        dataset_id=dataset.id,
        triggered_by=ctx.user.id,
        job_type=JobType.BATCH_CLEAN,
        engine="pyspark-3.5",
        status=JobStatus.QUEUED,
        records_in=dataset.row_count,
    )
    db.add(job)
    await db.flush()
    job.dataset = dataset

    if payload.run_inline:
        background_tasks.add_task(
            execute_spark_batch_pipeline,
            str(job.id),
            str(ctx.company.id),
            str(dataset.id),
            payload.missing_strategy,
            payload.deduplicate,
        )
    else:
        try:
            task = run_spark_batch_task.delay(
                str(job.id),
                str(ctx.company.id),
                str(dataset.id),
                payload.missing_strategy,
                payload.deduplicate,
            )
            job.celery_task_id = task.id
        except Exception:
            # Fallback to FastAPI background thread if Redis/Celery broker is unavailable
            background_tasks.add_task(
                execute_spark_batch_pipeline,
                str(job.id),
                str(ctx.company.id),
                str(dataset.id),
                payload.missing_strategy,
                payload.deduplicate,
            )

    await record_audit_log(
        db,
        action="job.batch_triggered",
        resource_type="processing_jobs",
        company_id=ctx.company.id,
        user_id=ctx.user.id,
        resource_id=str(job.id),
        details={
            "dataset_id": str(dataset.id),
            "missing_strategy": payload.missing_strategy,
            "deduplicate": payload.deduplicate,
        },
        request=request,
    )
    return ok(_to_job_summary(job))


@router.post("/{job_id}/cancel", response_model=APIResponse[ProcessingJobSummary])
async def cancel_job(
    job_id: UUID,
    request: Request,
    ctx: AuthenticatedContext = Depends(require_permissions("job:trigger")),
    db: AsyncSession = Depends(get_tenant_db),
) -> APIResponse[ProcessingJobSummary]:
    job = await db.scalar(
        select(ProcessingJob)
        .where(ProcessingJob.id == job_id, ProcessingJob.company_id == ctx.company.id)
        .options(selectinload(ProcessingJob.dataset))
    )
    if job is None:
        raise HTTPException(status_code=404, detail="Processing job not found.")
    if job.status in (JobStatus.SUCCEEDED, JobStatus.FAILED, JobStatus.CANCELLED):
        raise HTTPException(status_code=400, detail=f"Job already in terminal state '{job.status.value}'.")

    if job.celery_task_id:
        try:
            celery_app.control.revoke(job.celery_task_id, terminate=True)
        except Exception:
            pass

    job.status = JobStatus.CANCELLED
    job.completed_at = datetime.now(UTC)
    await record_audit_log(
        db,
        action="job.cancelled",
        resource_type="processing_jobs",
        company_id=ctx.company.id,
        user_id=ctx.user.id,
        resource_id=str(job.id),
        request=request,
    )
    return ok(_to_job_summary(job))
