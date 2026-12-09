from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthenticatedContext, get_tenant_db, require_permissions
from app.core.mongodb import get_mongo_db
from app.core.storage import delete_object, download_bytes
from app.models import Dataset
from app.models.enums import DatasetStatus
from app.schemas.common import APIResponse, PaginationMeta, ok
from app.schemas.ingestion import (
    ColumnProfile,
    DatasetPreviewResponse,
    DatasetProfileResponse,
    DatasetSummary,
)
from app.services.audit import record_audit_log
from app.services.ingestion.profiler import profile_tabular_bytes

router = APIRouter(prefix="/datasets", tags=["Datasets"])


def _to_summary(ds: Dataset) -> DatasetSummary:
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


@router.get("", response_model=APIResponse[list[DatasetSummary]])
async def list_datasets(
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=25, ge=1, le=100),
    search: str | None = Query(default=None),
    department: str | None = Query(default=None),
    status_filter: DatasetStatus | None = Query(default=None, alias="status"),
    ctx: AuthenticatedContext = Depends(require_permissions("dataset:read")),
    db: AsyncSession = Depends(get_tenant_db),
) -> APIResponse[list[DatasetSummary]]:
    conditions = [Dataset.company_id == ctx.company.id]
    if search:
        conditions.append(Dataset.name.ilike(f"%{search.strip()}%"))
    if department and department != "All":
        conditions.append(Dataset.department == department)
    if status_filter:
        conditions.append(Dataset.status == status_filter)

    total = int(await db.scalar(select(func.count()).select_from(Dataset).where(*conditions)) or 0)
    rows = (
        await db.scalars(
            select(Dataset)
            .where(*conditions)
            .order_by(Dataset.created_at.desc())
            .offset((page - 1) * limit)
            .limit(limit)
        )
    ).all()
    return ok(
        [_to_summary(d) for d in rows],
        meta=PaginationMeta(page=page, limit=limit, total=total),
    )


@router.get("/{dataset_id}", response_model=APIResponse[DatasetSummary])
async def get_dataset(
    dataset_id: UUID,
    ctx: AuthenticatedContext = Depends(require_permissions("dataset:read")),
    db: AsyncSession = Depends(get_tenant_db),
) -> APIResponse[DatasetSummary]:
    ds = await db.scalar(
        select(Dataset).where(Dataset.id == dataset_id, Dataset.company_id == ctx.company.id)
    )
    if ds is None:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    return ok(_to_summary(ds))


@router.get("/{dataset_id}/preview", response_model=APIResponse[DatasetPreviewResponse])
async def preview_dataset(
    dataset_id: UUID,
    limit: int = Query(default=25, ge=1, le=100),
    ctx: AuthenticatedContext = Depends(require_permissions("dataset:read")),
    db: AsyncSession = Depends(get_tenant_db),
) -> APIResponse[DatasetPreviewResponse]:
    ds = await db.scalar(
        select(Dataset).where(Dataset.id == dataset_id, Dataset.company_id == ctx.company.id)
    )
    if ds is None:
        raise HTTPException(status_code=404, detail="Dataset not found.")

    preview_rows: list[dict] = []
    columns_raw = ds.schema_json.get("columns", [])

    try:
        mongo = get_mongo_db()
        doc = await mongo["dataset_profiles"].find_one(
            {"company_id": str(ctx.company.id), "dataset_id": str(ds.id)}
        )
        if doc:
            preview_rows = (doc.get("preview_rows") or [])[:limit]
            if not columns_raw:
                columns_raw = doc.get("columns") or []
    except RuntimeError:
        pass

    if not preview_rows:
        try:
            raw_bytes = await download_bytes(ds.raw_uri)
            profile = profile_tabular_bytes(raw_bytes, ds.file_format, preview_limit=limit)
            preview_rows = profile.preview_rows
            if not columns_raw:
                columns_raw = profile.columns
        except Exception as exc:
            raise HTTPException(
                status_code=503,
                detail=f"Unable to fetch dataset preview from object storage: {exc}",
            ) from exc

    return ok(
        DatasetPreviewResponse(
            dataset_id=ds.id,
            name=ds.name,
            columns=[ColumnProfile(**c) for c in columns_raw],
            rows=preview_rows,
            total_rows=ds.row_count,
        )
    )


@router.get("/{dataset_id}/profile", response_model=APIResponse[DatasetProfileResponse])
async def get_dataset_profile(
    dataset_id: UUID,
    ctx: AuthenticatedContext = Depends(require_permissions("dataset:read")),
    db: AsyncSession = Depends(get_tenant_db),
) -> APIResponse[DatasetProfileResponse]:
    ds = await db.scalar(
        select(Dataset).where(Dataset.id == dataset_id, Dataset.company_id == ctx.company.id)
    )
    if ds is None:
        raise HTTPException(status_code=404, detail="Dataset not found.")

    columns = [ColumnProfile(**c) for c in ds.schema_json.get("columns", [])]
    duplicate_rows = int(ds.schema_json.get("duplicate_rows", 0))
    return ok(
        DatasetProfileResponse(
            dataset_id=ds.id,
            name=ds.name,
            row_count=ds.row_count,
            column_count=ds.column_count,
            duplicate_rows=duplicate_rows,
            quality_score=ds.quality_score,
            columns=columns,
        )
    )


@router.delete("/{dataset_id}", response_model=APIResponse[dict[str, str]])
async def delete_dataset(
    dataset_id: UUID,
    request: Request,
    ctx: AuthenticatedContext = Depends(require_permissions("dataset:delete")),
    db: AsyncSession = Depends(get_tenant_db),
) -> APIResponse[dict[str, str]]:
    ds = await db.scalar(
        select(Dataset).where(Dataset.id == dataset_id, Dataset.company_id == ctx.company.id)
    )
    if ds is None:
        raise HTTPException(status_code=404, detail="Dataset not found.")

    uris = [u for u in (ds.raw_uri, ds.silver_uri, ds.gold_uri) if u]
    await record_audit_log(
        db,
        action="dataset.deleted",
        resource_type="datasets",
        company_id=ctx.company.id,
        user_id=ctx.user.id,
        resource_id=str(ds.id),
        details={"name": ds.name},
        request=request,
    )
    await db.delete(ds)
    await db.flush()

    for uri in uris:
        try:
            await delete_object(uri)
        except Exception:
            pass

    try:
        mongo = get_mongo_db()
        await mongo["dataset_profiles"].delete_many(
            {"company_id": str(ctx.company.id), "dataset_id": str(dataset_id)}
        )
        await mongo["raw_json_records"].delete_many(
            {"company_id": str(ctx.company.id), "dataset_id": str(dataset_id)}
        )
    except RuntimeError:
        pass

    return ok({"message": f"Dataset '{ds.name}' deleted."})
