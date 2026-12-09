from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import AuthenticatedContext, get_tenant_db, require_permissions
from app.core.mongodb import get_mongo_db
from app.core.security import decrypt_secret, encrypt_secret
from app.core.storage import delete_object, upload_bytes
from app.models import Company, DataSource, Dataset, ProcessingJob
from app.models.enums import DatasetStatus, JobStatus, JobType, SourceType
from app.schemas.common import APIResponse, ok
from app.schemas.ingestion import (
    DataSourceCreateRequest,
    DataSourceSummary,
    DatasetSummary,
)
from app.schemas.realtime import StreamDispatchResponse, StreamIngestBatchRequest
from app.services.audit import record_audit_log
from app.services.ingestion.connectors import (
    pull_postgres_snapshot,
    pull_rest_api_snapshot,
    validate_external_url,
)
from app.services.ingestion.profiler import profile_tabular_bytes
from app.services.ingestion.validator import sanitize_filename, validate_upload_bytes
from app.services.streaming.stream_manager import dispatch_stream_events

router = APIRouter(prefix="/ingest", tags=["Data Ingestion"])

FORMAT_TO_SOURCE_TYPE = {
    "CSV": SourceType.CSV_UPLOAD,
    "XLSX": SourceType.EXCEL_UPLOAD,
    "JSON": SourceType.JSON_UPLOAD,
}


def _to_dataset_summary(ds: Dataset) -> DatasetSummary:
    return DatasetSummary(
        id=ds.id,
        company_id=ds.company_id,
        source_id=ds.source_id,
        name=ds.name,
        department=ds.department,
        file_format=ds.file_format,
        raw_uri=ds.raw_uri,
        silver_uri=ds.silver_uri,
        gold_uri=ds.gold_uri,
        row_count=ds.row_count,
        column_count=ds.column_count,
        size_bytes=ds.size_bytes,
        quality_score=ds.quality_score,
        schema_json=ds.schema_json,
        status=ds.status,
        is_simulated=ds.is_simulated,
        created_at=ds.created_at,
    )


def _mask_target(source_type: SourceType, config: dict[str, Any]) -> str:
    if source_type == SourceType.POSTGRES:
        return f"postgres://{config.get('host', '***')}:{config.get('port', 5432)}/{config.get('database', '')}"
    if source_type == SourceType.REST_API:
        return str(config.get("url", "https://***"))
    if source_type == SourceType.KAFKA_STREAM:
        return f"topic:{config.get('topic', 'tenant.events')}"
    return source_type.value


async def _enforce_plan_quotas(
    db: AsyncSession,
    company_id: UUID,
    new_bytes: int,
    new_rows: int,
) -> None:
    company = await db.scalar(
        select(Company).where(Company.id == company_id).options(selectinload(Company.plan))
    )
    if company is None:
        raise HTTPException(status_code=404, detail="Company not found.")

    used_bytes = int(
        await db.scalar(
            select(func.coalesce(func.sum(Dataset.size_bytes), 0)).where(
                Dataset.company_id == company_id
            )
        )
        or 0
    )
    max_bytes = company.plan.max_storage_mb * 1024 * 1024
    if used_bytes + new_bytes > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Storage quota exceeded for '{company.plan.name}' plan ({company.plan.max_storage_mb} MB).",
        )
    if new_rows > company.plan.max_rows_per_dataset:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Row count ({new_rows}) exceeds '{company.plan.name}' limit ({company.plan.max_rows_per_dataset}).",
        )


async def _persist_mongo_profile(
    company_id: UUID,
    dataset_id: UUID,
    profile_columns: list[dict[str, Any]],
    duplicate_rows: int,
    preview_rows: list[dict[str, Any]],
    raw_records_sample: list[dict[str, Any]],
) -> None:
    try:
        mongo = get_mongo_db()
        await mongo["dataset_profiles"].update_one(
            {"company_id": str(company_id), "dataset_id": str(dataset_id)},
            {
                "$set": {
                    "company_id": str(company_id),
                    "dataset_id": str(dataset_id),
                    "columns": profile_columns,
                    "duplicate_rows": duplicate_rows,
                    "preview_rows": preview_rows,
                    "updated_at": datetime.now(UTC).isoformat(),
                }
            },
            upsert=True,
        )
        if raw_records_sample:
            docs = [
                {"company_id": str(company_id), "dataset_id": str(dataset_id), "record": rec}
                for rec in raw_records_sample
            ]
            await mongo["raw_json_records"].insert_many(docs)
    except RuntimeError:
        # MongoDB optional in isolated unit tests
        pass


@router.post("/upload", response_model=APIResponse[DatasetSummary], status_code=201)
async def upload_dataset(
    request: Request,
    file: UploadFile = File(...),
    name: str | None = Form(default=None),
    department: str = Form(default="General"),
    is_simulated: bool = Form(default=False),
    ctx: AuthenticatedContext = Depends(require_permissions("dataset:upload")),
    db: AsyncSession = Depends(get_tenant_db),
) -> APIResponse[DatasetSummary]:
    raw_bytes = await file.read()
    validated = validate_upload_bytes(file.filename or "upload.csv", raw_bytes)
    profile = profile_tabular_bytes(raw_bytes, validated.file_format)

    await _enforce_plan_quotas(db, ctx.company.id, validated.size_bytes, profile.row_count)

    dataset_id = uuid.uuid4()
    s3_key = f"bronze/company_{ctx.company.id}/dataset_{dataset_id}/{validated.safe_filename}"
    try:
        raw_uri = await upload_bytes(s3_key, raw_bytes, validated.content_type)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Object storage upload failed (verify MinIO is running): {exc}",
        ) from exc

    try:
        source_type = FORMAT_TO_SOURCE_TYPE[validated.file_format]
        source = DataSource(
            company_id=ctx.company.id,
            name=f"Upload: {validated.safe_filename}",
            source_type=source_type,
            is_active=True,
            last_synced_at=datetime.now(UTC),
        )
        db.add(source)
        await db.flush()

        dataset = Dataset(
            id=dataset_id,
            company_id=ctx.company.id,
            source_id=source.id,
            uploaded_by=ctx.user.id,
            name=(name or validated.safe_filename).strip()[:200],
            department=department.strip()[:100] or "General",
            file_format=validated.file_format,
            raw_uri=raw_uri,
            row_count=profile.row_count,
            column_count=profile.column_count,
            size_bytes=validated.size_bytes,
            quality_score=profile.quality_score,
            schema_json={
                "columns": profile.columns,
                "duplicate_rows": profile.duplicate_rows,
            },
            status=DatasetStatus.RAW,
            is_simulated=is_simulated,
        )
        db.add(dataset)
        await db.flush()

        await record_audit_log(
            db,
            action="dataset.uploaded",
            resource_type="datasets",
            company_id=ctx.company.id,
            user_id=ctx.user.id,
            resource_id=str(dataset.id),
            details={
                "filename": validated.safe_filename,
                "rows": profile.row_count,
                "size_bytes": validated.size_bytes,
            },
            request=request,
        )
    except Exception:
        try:
            await delete_object(raw_uri)
        except Exception:
            pass
        raise

    await _persist_mongo_profile(
        ctx.company.id,
        dataset_id,
        profile.columns,
        profile.duplicate_rows,
        profile.preview_rows,
        profile.raw_records_sample,
    )
    return ok(_to_dataset_summary(dataset))


@router.get("/history", response_model=APIResponse[list[DatasetSummary]])
async def upload_history(
    ctx: AuthenticatedContext = Depends(require_permissions("dataset:read")),
    db: AsyncSession = Depends(get_tenant_db),
) -> APIResponse[list[DatasetSummary]]:
    rows = (
        await db.scalars(
            select(Dataset)
            .where(Dataset.company_id == ctx.company.id)
            .order_by(Dataset.created_at.desc())
            .limit(25)
        )
    ).all()
    return ok([_to_dataset_summary(d) for d in rows])


@router.post("/sources", response_model=APIResponse[DataSourceSummary], status_code=201)
async def create_data_source(
    request: Request,
    payload: DataSourceCreateRequest,
    ctx: AuthenticatedContext = Depends(require_permissions("dataset:upload")),
    db: AsyncSession = Depends(get_tenant_db),
) -> APIResponse[DataSourceSummary]:
    if payload.source_type == "rest_api":
        validate_external_url(str(payload.config.get("url", "")))
    elif payload.source_type == "postgres":
        for req_key in ("host", "database", "username", "password", "table"):
            if not payload.config.get(req_key):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"PostgreSQL connector requires '{req_key}'.",
                )

    source_enum = SourceType(payload.source_type)
    encrypted = encrypt_secret(json.dumps(payload.config))
    source = DataSource(
        company_id=ctx.company.id,
        name=payload.name.strip(),
        source_type=source_enum,
        encrypted_config=encrypted,
        sync_schedule=payload.sync_schedule,
        is_active=True,
    )
    db.add(source)
    await db.flush()

    await record_audit_log(
        db,
        action="datasource.created",
        resource_type="data_sources",
        company_id=ctx.company.id,
        user_id=ctx.user.id,
        resource_id=str(source.id),
        details={"source_type": source_enum.value, "name": source.name},
        request=request,
    )
    return ok(
        DataSourceSummary(
            id=source.id,
            company_id=source.company_id,
            name=source.name,
            source_type=source.source_type,
            sync_schedule=source.sync_schedule,
            is_active=source.is_active,
            last_synced_at=source.last_synced_at,
            masked_target=_mask_target(source.source_type, payload.config),
            created_at=source.created_at,
        )
    )


@router.get("/sources", response_model=APIResponse[list[DataSourceSummary]])
async def list_data_sources(
    ctx: AuthenticatedContext = Depends(require_permissions("dataset:read")),
    db: AsyncSession = Depends(get_tenant_db),
) -> APIResponse[list[DataSourceSummary]]:
    sources = (
        await db.scalars(
            select(DataSource)
            .where(
                DataSource.company_id == ctx.company.id,
                DataSource.source_type.in_(
                    [SourceType.POSTGRES, SourceType.MYSQL, SourceType.REST_API, SourceType.KAFKA_STREAM]
                ),
            )
            .order_by(DataSource.created_at.desc())
        )
    ).all()

    items: list[DataSourceSummary] = []
    for s in sources:
        cfg: dict[str, Any] = {}
        if s.encrypted_config:
            try:
                cfg = json.loads(decrypt_secret(s.encrypted_config))
            except Exception:
                cfg = {}
        items.append(
            DataSourceSummary(
                id=s.id,
                company_id=s.company_id,
                name=s.name,
                source_type=s.source_type,
                sync_schedule=s.sync_schedule,
                is_active=s.is_active,
                last_synced_at=s.last_synced_at,
                masked_target=_mask_target(s.source_type, cfg),
                created_at=s.created_at,
            )
        )
    return ok(items)


@router.post("/sources/{source_id}/sync", response_model=APIResponse[DatasetSummary])
async def sync_data_source(
    source_id: UUID,
    request: Request,
    ctx: AuthenticatedContext = Depends(require_permissions("dataset:upload")),
    db: AsyncSession = Depends(get_tenant_db),
) -> APIResponse[DatasetSummary]:
    source = await db.scalar(
        select(DataSource).where(DataSource.id == source_id, DataSource.company_id == ctx.company.id)
    )
    if source is None:
        raise HTTPException(status_code=404, detail="Data source not found.")
    if not source.encrypted_config:
        raise HTTPException(status_code=400, detail="Data source has no sync configuration.")

    config = json.loads(decrypt_secret(source.encrypted_config))
    started_at = datetime.now(UTC)

    if source.source_type == SourceType.POSTGRES:
        raw_bytes, fmt = await pull_postgres_snapshot(config)
    elif source.source_type == SourceType.REST_API:
        raw_bytes, fmt = await pull_rest_api_snapshot(config)
    else:
        raise HTTPException(status_code=400, detail="On-demand sync supports postgres and rest_api sources.")

    profile = profile_tabular_bytes(raw_bytes, fmt)
    await _enforce_plan_quotas(db, ctx.company.id, len(raw_bytes), profile.row_count)

    dataset_id = uuid.uuid4()
    ext = fmt.lower()
    safe_name = f"{sanitize_filename(source.name)}_sync.{ext}"
    s3_key = f"bronze/company_{ctx.company.id}/dataset_{dataset_id}/{safe_name}"
    raw_uri = await upload_bytes(
        s3_key, raw_bytes, "text/csv" if fmt == "CSV" else "application/json"
    )

    dataset = Dataset(
        id=dataset_id,
        company_id=ctx.company.id,
        source_id=source.id,
        uploaded_by=ctx.user.id,
        name=safe_name,
        department=str(config.get("department", "General")),
        file_format=fmt,
        raw_uri=raw_uri,
        row_count=profile.row_count,
        column_count=profile.column_count,
        size_bytes=len(raw_bytes),
        quality_score=profile.quality_score,
        schema_json={"columns": profile.columns, "duplicate_rows": profile.duplicate_rows},
        status=DatasetStatus.RAW,
        is_simulated=False,
    )
    db.add(dataset)
    await db.flush()

    completed_at = datetime.now(UTC)
    db.add(
        ProcessingJob(
            company_id=ctx.company.id,
            dataset_id=dataset.id,
            triggered_by=ctx.user.id,
            job_type=JobType.EXTERNAL_SYNC,
            engine="fastapi-connector",
            status=JobStatus.SUCCEEDED,
            records_in=profile.row_count,
            records_out=profile.row_count,
            records_dropped=0,
            duration_ms=int((completed_at - started_at).total_seconds() * 1000),
            started_at=started_at,
            completed_at=completed_at,
        )
    )
    source.last_synced_at = completed_at

    await record_audit_log(
        db,
        action="datasource.synced",
        resource_type="data_sources",
        company_id=ctx.company.id,
        user_id=ctx.user.id,
        resource_id=str(source.id),
        details={"dataset_id": str(dataset.id), "rows": profile.row_count},
        request=request,
    )
    await _persist_mongo_profile(
        ctx.company.id,
        dataset_id,
        profile.columns,
        profile.duplicate_rows,
        profile.preview_rows,
        profile.raw_records_sample,
    )
    return ok(_to_dataset_summary(dataset))


@router.delete("/sources/{source_id}", response_model=APIResponse[dict[str, str]])
async def delete_data_source(
    source_id: UUID,
    request: Request,
    ctx: AuthenticatedContext = Depends(require_permissions("dataset:delete")),
    db: AsyncSession = Depends(get_tenant_db),
) -> APIResponse[dict[str, str]]:
    source = await db.scalar(
        select(DataSource).where(DataSource.id == source_id, DataSource.company_id == ctx.company.id)
    )
    if source is None:
        raise HTTPException(status_code=404, detail="Data source not found.")

    await record_audit_log(
        db,
        action="datasource.deleted",
        resource_type="data_sources",
        company_id=ctx.company.id,
        user_id=ctx.user.id,
        resource_id=str(source.id),
        request=request,
    )
    await db.delete(source)
    return ok({"message": "Data source deleted."})


@router.post("/events", response_model=APIResponse[StreamDispatchResponse], status_code=202)
async def ingest_stream_events(
    request: Request,
    payload: StreamIngestBatchRequest,
    ctx: AuthenticatedContext = Depends(require_permissions("dataset:upload")),
    db: AsyncSession = Depends(get_tenant_db),
) -> APIResponse[StreamDispatchResponse]:
    """Ingest live JSON business events into Kafka (or direct Redis/Postgres fallback)."""
    raw_events = [evt.model_dump() for evt in payload.events]
    result = await dispatch_stream_events(ctx.company.id, raw_events, db)

    await record_audit_log(
        db,
        action="ingest.events",
        resource_type="notifications",
        company_id=ctx.company.id,
        user_id=ctx.user.id,
        details={
            "accepted": result.accepted_count,
            "flagged": result.flagged_count,
            "transport": result.transport,
        },
        request=request,
    )
    return ok(
        StreamDispatchResponse(
            accepted_count=result.accepted_count,
            flagged_count=result.flagged_count,
            transport=result.transport,
            events=result.events,
        )
    )
