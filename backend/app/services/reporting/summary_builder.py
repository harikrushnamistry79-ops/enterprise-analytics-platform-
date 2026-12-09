from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AnalyticsResult, Company, Dataset, MLModel, Notification, ProcessingJob
from app.models.enums import JobStatus, NotificationCategory


def assemble_executive_summary(
    *,
    report_title: str,
    report_type: str,
    company: Company | None,
    datasets: list[Dataset],
    jobs: list[ProcessingJob],
    models: list[MLModel],
    anomalies: list[Notification],
    analytics_rows: list[AnalyticsResult],
) -> dict[str, Any]:
    """Assemble standardized executive KPIs and inventory tables from queried ORM records."""
    total_records = sum(int(d.row_count) for d in datasets)
    quality_scores = [float(d.quality_score) for d in datasets if d.quality_score is not None]
    avg_quality = round(sum(quality_scores) / len(quality_scores), 2) if quality_scores else 0.0
    succeeded_jobs = sum(1 for j in jobs if j.status == JobStatus.SUCCEEDED)

    business_revenue = 0.0
    for ar in analytics_rows:
        summary = ar.metrics_json.get("numeric_summary", {})
        for key in ("net_revenue", "revenue", "sales", "amount", "amount_usd"):
            if key in summary and isinstance(summary[key], dict):
                business_revenue += float(summary[key].get("sum", 0.0))
                break

    return {
        "report_title": report_title,
        "report_type": report_type,
        "company_name": company.name if company else "Enterprise Tenant",
        "industry": company.industry.value if company else "general",
        "generated_at": datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"),
        "kpis": {
            "total_datasets": len(datasets),
            "total_records_processed": total_records,
            "avg_data_quality_score": avg_quality,
            "succeeded_jobs": succeeded_jobs,
            "active_ml_models": sum(1 for m in models if m.is_active),
            "anomaly_alerts": len(anomalies),
            "business_revenue": round(business_revenue, 2),
        },
        "datasets": [
            {
                "name": d.name,
                "department": d.department,
                "format": d.file_format,
                "rows": d.row_count,
                "quality_score": d.quality_score or 0.0,
                "status": d.status.value,
            }
            for d in datasets
        ],
        "ml_models": [
            {
                "name": m.name,
                "task": m.task_type.value,
                "algorithm": m.algorithm,
                "version": m.version,
                "active": m.is_active,
            }
            for m in models
        ],
        "anomalies": [
            {
                "title": a.title,
                "severity": a.severity.value,
                "message": a.message,
                "simulated": a.is_simulated,
            }
            for a in anomalies
        ],
    }


def build_executive_summary_sync(
    session: Session,
    company_id: UUID,
    report_title: str,
    report_type: str,
) -> dict[str, Any]:
    """Collect tenant KPIs synchronously for Celery Beat report generation."""
    company = session.scalar(select(Company).where(Company.id == company_id))
    datasets = list(
        session.scalars(
            select(Dataset)
            .where(Dataset.company_id == company_id)
            .order_by(Dataset.created_at.desc())
            .limit(20)
        ).all()
    )
    jobs = list(
        session.scalars(
            select(ProcessingJob)
            .where(ProcessingJob.company_id == company_id)
            .order_by(ProcessingJob.created_at.desc())
            .limit(20)
        ).all()
    )
    models = list(
        session.scalars(
            select(MLModel)
            .where(MLModel.company_id == company_id)
            .order_by(MLModel.created_at.desc())
            .limit(10)
        ).all()
    )
    anomalies = list(
        session.scalars(
            select(Notification)
            .where(
                Notification.company_id == company_id,
                Notification.category == NotificationCategory.ANOMALY,
            )
            .order_by(Notification.created_at.desc())
            .limit(10)
        ).all()
    )
    analytics_rows = list(
        session.scalars(
            select(AnalyticsResult)
            .where(AnalyticsResult.company_id == company_id)
            .order_by(AnalyticsResult.created_at.desc())
            .limit(10)
        ).all()
    )
    return assemble_executive_summary(
        report_title=report_title,
        report_type=report_type,
        company=company,
        datasets=datasets,
        jobs=jobs,
        models=models,
        anomalies=anomalies,
        analytics_rows=analytics_rows,
    )
