from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthenticatedContext, get_tenant_db, require_permissions
from app.models import AnalyticsResult, Dataset
from app.models.enums import AnalysisType
from app.schemas.analytics import (
    ComparativePrescriptiveResponse,
    CorrelationAnalyticsResponse,
    DashboardResponse,
    DescriptiveAnalyticsResponse,
    DiagnosticAnalyticsResponse,
    TrendPredictiveResponse,
)
from app.schemas.common import APIResponse, ok
from app.services.analytics.dashboard_service import build_company_dashboard
from app.services.analytics.engine import (
    compute_comparative_and_prescriptive,
    compute_correlation_analysis,
    compute_descriptive_stats,
    compute_diagnostic_analysis,
    compute_trend_and_predictive,
    load_dataset_dataframe,
)

router = APIRouter(prefix="/analytics", tags=["Data Analytics"])


async def _load_tenant_dataset(
    db: AsyncSession, company_id: UUID, dataset_id: UUID
) -> Dataset:
    ds = await db.scalar(
        select(Dataset).where(Dataset.id == dataset_id, Dataset.company_id == company_id)
    )
    if ds is None:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    return ds


@router.get("/dashboard", response_model=APIResponse[DashboardResponse])
async def get_dashboard_overview(
    date_range: str = Query(default="30d"),
    department: str = Query(default="All"),
    dataset_id: str = Query(default="All"),
    ctx: AuthenticatedContext = Depends(require_permissions("analytics:read")),
    db: AsyncSession = Depends(get_tenant_db),
) -> APIResponse[DashboardResponse]:
    dashboard = await build_company_dashboard(
        db=db,
        company_id=ctx.company.id,
        date_range=date_range,
        department=department,
        dataset_id=dataset_id,
    )
    return ok(dashboard)


@router.get("/descriptive/{dataset_id}", response_model=APIResponse[DescriptiveAnalyticsResponse])
async def get_descriptive_analytics(
    dataset_id: UUID,
    ctx: AuthenticatedContext = Depends(require_permissions("analytics:read")),
    db: AsyncSession = Depends(get_tenant_db),
) -> APIResponse[DescriptiveAnalyticsResponse]:
    ds = await _load_tenant_dataset(db, ctx.company.id, dataset_id)
    df = await load_dataset_dataframe(ds)
    result = compute_descriptive_stats(df)

    db.add(
        AnalyticsResult(
            company_id=ctx.company.id,
            dataset_id=ds.id,
            analysis_type=AnalysisType.DESCRIPTIVE,
            metrics_json=result,
        )
    )
    return ok(DescriptiveAnalyticsResponse(dataset_id=ds.id, dataset_name=ds.name, **result))


@router.get("/diagnostic/{dataset_id}", response_model=APIResponse[DiagnosticAnalyticsResponse])
async def get_diagnostic_analytics(
    dataset_id: UUID,
    ctx: AuthenticatedContext = Depends(require_permissions("analytics:read")),
    db: AsyncSession = Depends(get_tenant_db),
) -> APIResponse[DiagnosticAnalyticsResponse]:
    ds = await _load_tenant_dataset(db, ctx.company.id, dataset_id)
    df = await load_dataset_dataframe(ds)
    result = compute_diagnostic_analysis(df)

    db.add(
        AnalyticsResult(
            company_id=ctx.company.id,
            dataset_id=ds.id,
            analysis_type=AnalysisType.DIAGNOSTIC,
            metrics_json=result,
        )
    )
    return ok(DiagnosticAnalyticsResponse(dataset_id=ds.id, dataset_name=ds.name, **result))


@router.get("/correlations/{dataset_id}", response_model=APIResponse[CorrelationAnalyticsResponse])
async def get_correlation_analytics(
    dataset_id: UUID,
    ctx: AuthenticatedContext = Depends(require_permissions("analytics:read")),
    db: AsyncSession = Depends(get_tenant_db),
) -> APIResponse[CorrelationAnalyticsResponse]:
    ds = await _load_tenant_dataset(db, ctx.company.id, dataset_id)
    df = await load_dataset_dataframe(ds)
    result = compute_correlation_analysis(df)

    db.add(
        AnalyticsResult(
            company_id=ctx.company.id,
            dataset_id=ds.id,
            analysis_type=AnalysisType.CORRELATION,
            metrics_json={
                "columns": result["columns"],
                "top_pairs": result["top_pairs"],
            },
        )
    )
    return ok(CorrelationAnalyticsResponse(dataset_id=ds.id, dataset_name=ds.name, **result))


@router.get("/trends/{dataset_id}", response_model=APIResponse[TrendPredictiveResponse])
async def get_trend_analytics(
    dataset_id: UUID,
    horizon: int = Query(default=3, ge=1, le=12),
    ctx: AuthenticatedContext = Depends(require_permissions("analytics:read")),
    db: AsyncSession = Depends(get_tenant_db),
) -> APIResponse[TrendPredictiveResponse]:
    ds = await _load_tenant_dataset(db, ctx.company.id, dataset_id)
    df = await load_dataset_dataframe(ds)
    result = compute_trend_and_predictive(df, horizon=horizon)

    db.add(
        AnalyticsResult(
            company_id=ctx.company.id,
            dataset_id=ds.id,
            analysis_type=AnalysisType.TREND,
            metrics_json=result,
        )
    )
    return ok(TrendPredictiveResponse(dataset_id=ds.id, dataset_name=ds.name, **result))


@router.get("/compare/{dataset_id}", response_model=APIResponse[ComparativePrescriptiveResponse])
async def get_comparative_prescriptive(
    dataset_id: UUID,
    ctx: AuthenticatedContext = Depends(require_permissions("analytics:read")),
    db: AsyncSession = Depends(get_tenant_db),
) -> APIResponse[ComparativePrescriptiveResponse]:
    ds = await _load_tenant_dataset(db, ctx.company.id, dataset_id)
    df = await load_dataset_dataframe(ds)
    desc = compute_descriptive_stats(df)
    diag = compute_diagnostic_analysis(df)
    corr = compute_correlation_analysis(df)
    result = compute_comparative_and_prescriptive(df, desc, diag, corr)

    db.add(
        AnalyticsResult(
            company_id=ctx.company.id,
            dataset_id=ds.id,
            analysis_type=AnalysisType.COMPARATIVE,
            metrics_json=result,
        )
    )
    return ok(ComparativePrescriptiveResponse(dataset_id=ds.id, dataset_name=ds.name, **result))
