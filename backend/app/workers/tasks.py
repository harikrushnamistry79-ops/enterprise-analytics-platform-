from __future__ import annotations

from app.services.reporting.report_runner import (
    collect_due_report_jobs,
    execute_report_generation,
)
from app.workers.celery_app import celery_app
from app.workers.spark_runner import execute_spark_batch_pipeline


@celery_app.task(name="spark.run_batch_pipeline", bind=True)
def run_spark_batch_task(
    self,
    job_id: str,
    company_id: str,
    dataset_id: str,
    missing_strategy: str = "auto",
    deduplicate: bool = True,
) -> dict[str, object]:
    """Celery task wrapper executing the PySpark Medallion pipeline."""
    return execute_spark_batch_pipeline(
        job_id=job_id,
        company_id=company_id,
        dataset_id=dataset_id,
        missing_strategy=missing_strategy,
        deduplicate=deduplicate,
    )


@celery_app.task(name="reporting.generate_report", bind=True)
def run_report_generation_task(
    self,
    report_id: str,
    company_id: str,
) -> dict[str, object]:
    """Celery task wrapper generating and emailing a PDF/Excel report."""
    return execute_report_generation(report_id=report_id, company_id=company_id)


@celery_app.task(name="reporting.dispatch_due_reports")
def dispatch_due_reports_task() -> dict[str, int]:
    """Periodic Celery Beat task dispatching all due daily/weekly/monthly reports."""
    due_items = collect_due_report_jobs()
    for report_id, company_id in due_items:
        run_report_generation_task.delay(report_id, company_id)
    return {"dispatched": len(due_items)}
