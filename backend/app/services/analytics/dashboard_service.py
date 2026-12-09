from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.redis_client import get_redis
from app.models import (
    AnalyticsResult,
    Dataset,
    MLModel,
    Notification,
    ProcessingJob,
)
from app.models.enums import JobStatus, NotificationCategory
from app.schemas.analytics import DashboardKPIs, DashboardResponse

RANGE_DAYS = {"7d": 7, "30d": 30, "90d": 90, "1y": 365}


async def build_company_dashboard(
    db: AsyncSession,
    company_id: UUID,
    date_range: str = "30d",
    department: str = "All",
    dataset_id: str = "All",
) -> DashboardResponse:
    """Build tenant KPI dashboard from PostgreSQL with 60s Redis caching."""
    cache_raw = f"{company_id}:{date_range}:{department}:{dataset_id}"
    cache_key = f"kpi:company:{company_id}:{hashlib.sha256(cache_raw.encode()).hexdigest()[:12]}"

    try:
        redis = get_redis()
        cached_blob = await redis.get(cache_key)
        if cached_blob:
            data = json.loads(cached_blob)
            data["cached"] = True
            return DashboardResponse(**data)
    except Exception:
        redis = None

    since = datetime.now(UTC) - timedelta(days=RANGE_DAYS.get(date_range, 30))

    ds_conditions = [Dataset.company_id == company_id, Dataset.created_at >= since]
    if department and department != "All":
        ds_conditions.append(Dataset.department == department)
    if dataset_id and dataset_id != "All":
        try:
            ds_conditions.append(Dataset.id == UUID(dataset_id))
        except ValueError:
            pass

    datasets = (await db.scalars(select(Dataset).where(*ds_conditions))).all()
    total_datasets = len(datasets)
    total_records = sum(int(d.row_count) for d in datasets)
    quality_scores = [float(d.quality_score) for d in datasets if d.quality_score is not None]
    avg_quality = round(sum(quality_scores) / len(quality_scores), 1) if quality_scores else 0.0

    active_jobs = int(
        await db.scalar(
            select(func.count())
            .select_from(ProcessingJob)
            .where(
                ProcessingJob.company_id == company_id,
                ProcessingJob.status.in_([JobStatus.QUEUED, JobStatus.RUNNING]),
            )
        )
        or 0
    )

    completed_jobs = (
        await db.scalars(
            select(ProcessingJob)
            .where(
                ProcessingJob.company_id == company_id,
                ProcessingJob.status == JobStatus.SUCCEEDED,
            )
            .order_by(ProcessingJob.created_at.desc())
            .limit(10)
        )
    ).all()

    speeds: list[float] = []
    system_perf: list[dict] = []
    for job in reversed(completed_jobs):
        dur_sec = max(0.001, (job.duration_ms or 1000) / 1000.0)
        rps = round(job.records_out / dur_sec, 1)
        speeds.append(rps)
        system_perf.append(
            {
                "time": job.created_at.strftime("%H:%M"),
                "rowsPerSec": rps,
                "cpuPct": min(95, max(15, round(rps / 1000, 1))),
                "kafkaLag": 0,
            }
        )

    avg_speed = round(sum(speeds) / len(speeds), 1) if speeds else 0.0

    # Aggregate revenue/metric from materialized Gold AnalyticsResult summaries
    analytics_rows = (
        await db.scalars(
            select(AnalyticsResult)
            .where(AnalyticsResult.company_id == company_id)
            .order_by(AnalyticsResult.created_at.desc())
            .limit(10)
        )
    ).all()

    business_revenue = 0.0
    for ar in analytics_rows:
        summary = ar.metrics_json.get("numeric_summary", {})
        for key in ("net_revenue", "revenue", "sales", "amount", "amount_usd"):
            if key in summary and isinstance(summary[key], dict):
                business_revenue += float(summary[key].get("sum", 0.0))
                break

    models = (
        await db.scalars(
            select(MLModel)
            .where(MLModel.company_id == company_id)
            .order_by(MLModel.created_at.desc())
            .limit(5)
        )
    ).all()
    ml_models = [
        {
            "id": str(m.id),
            "name": m.name,
            "taskType": m.task_type.value,
            "algorithm": m.algorithm,
            "version": m.version,
            "metrics": m.metrics_json,
        }
        for m in models
    ]

    alerts = (
        await db.scalars(
            select(Notification)
            .where(
                Notification.company_id == company_id,
                Notification.category == NotificationCategory.ANOMALY,
            )
            .order_by(Notification.created_at.desc())
            .limit(5)
        )
    ).all()
    recent_alerts = [
        {
            "id": str(a.id),
            "timestamp": a.created_at.strftime("%H:%M:%S"),
            "eventType": "anomaly",
            "department": "Risk",
            "amount": 0,
            "status": "flagged",
            "summary": a.message,
            "isSimulated": a.is_simulated,
        }
        for a in alerts
    ]

    # Build monthly dataset ingestion trend if live data exists
    monthly_counts: dict[str, int] = {}
    for ds in datasets:
        bucket = ds.created_at.strftime("%b")
        monthly_counts[bucket] = monthly_counts.get(bucket, 0) + int(ds.row_count)

    revenue_trend = [
        {"month": m, "revenue": round(business_revenue / max(1, len(monthly_counts)), 2), "forecast": round(business_revenue / max(1, len(monthly_counts)) * 1.05, 2)}
        for m in monthly_counts
    ]
    customer_growth = [{"month": m, "customers": cnt} for m, cnt in monthly_counts.items()]

    response = DashboardResponse(
        kpis=DashboardKPIs(
            total_records_processed=total_records,
            total_datasets=total_datasets,
            active_processing_jobs=active_jobs,
            processing_speed_rows_per_sec=avg_speed,
            data_quality_score=avg_quality,
            business_revenue=round(business_revenue, 2),
        ),
        revenue_trend=revenue_trend,
        customer_growth=customer_growth,
        system_performance=system_perf,
        ml_models=ml_models,
        recent_alerts=recent_alerts,
        cached=False,
    )

    if redis is not None:
        try:
            await redis.setex(cache_key, 60, response.model_dump_json())
        except Exception:
            pass

    return response
