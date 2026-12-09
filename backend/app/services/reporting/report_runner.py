from __future__ import annotations

import logging
from datetime import UTC, datetime
from uuid import UUID

from croniter import croniter
from fastapi import HTTPException, status
from sqlalchemy import select, text

from app.core.config import settings
from app.core.email import send_report_email_sync
from app.core.storage import ensure_bucket_exists, get_s3_client
from app.models import Notification, Report
from app.models.enums import NotificationCategory, NotificationSeverity, ReportFormat
from app.services.reporting.excel_generator import render_xlsx_report
from app.services.reporting.pdf_generator import render_pdf_report
from app.services.reporting.summary_builder import build_executive_summary_sync
from app.workers.spark_runner import SyncSessionLocal, tenant_sync_session

logger = logging.getLogger(__name__)

DEFAULT_CRONS = {
    "daily": "0 8 * * *",
    "weekly": "0 9 * * 1",
    "monthly": "0 8 1 * *",
    "adhoc": None,
}


def resolve_cron_expression(report_type: str, custom_cron: str | None) -> str | None:
    expr = (custom_cron or "").strip() or DEFAULT_CRONS.get(report_type)
    if expr is not None and not croniter.is_valid(expr):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid cron expression: '{expr}'",
        )
    return expr


def compute_next_run(cron_expr: str | None, base_time: datetime | None = None) -> datetime | None:
    if not cron_expr:
        return None
    ref = base_time or datetime.now(UTC)
    return croniter(cron_expr, ref).get_next(datetime)


def execute_report_generation(report_id: str, company_id: str) -> dict[str, object]:
    """Generate PDF/Excel summary, upload to MinIO, email recipients, and update schedule."""
    with tenant_sync_session(company_id) as session:
        report = session.scalar(
            select(Report).where(
                Report.id == UUID(report_id),
                Report.company_id == UUID(company_id),
            )
        )
        if report is None:
            raise ValueError("Report record not found.")

        summary = build_executive_summary_sync(
            session=session,
            company_id=UUID(company_id),
            report_title=report.title,
            report_type=report.report_type.value,
        )
        is_pdf = report.format == ReportFormat.PDF
        file_bytes = render_pdf_report(summary) if is_pdf else render_xlsx_report(summary)
        ext = "pdf" if is_pdf else "xlsx"
        mime = (
            "application/pdf"
            if is_pdf
            else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
        filename = f"report_{report_id[:8]}.{ext}"

        bucket = ensure_bucket_exists(settings.MINIO_BUCKET)
        key = f"reports/company_{company_id}/{report_id}.{ext}"
        get_s3_client().put_object(Bucket=bucket, Key=key, Body=file_bytes, ContentType=mime)
        artifact_uri = f"s3a://{bucket}/{key}"

        now = datetime.now(UTC)
        report.artifact_uri = artifact_uri
        report.last_run_at = now
        report.next_run_at = compute_next_run(report.cron_expression, now)
        report.status = "scheduled" if report.cron_expression else "ready"

        emailed = send_report_email_sync(
            to_emails=list(report.recipient_emails or []),
            report_title=report.title,
            company_name=str(summary["company_name"]),
            filename=filename,
            file_bytes=file_bytes,
            is_pdf=is_pdf,
        )

        session.add(
            Notification(
                company_id=UUID(company_id),
                severity=NotificationSeverity.INFO,
                category=NotificationCategory.REPORT,
                title=f"Report ready: {report.title}",
                message=(
                    f"Generated {ext.upper()} summary ({len(file_bytes)} bytes)."
                    + (" Emailed recipients." if emailed else "")
                ),
                is_read=False,
                is_simulated=False,
            )
        )

    return {
        "report_id": report_id,
        "artifact_uri": artifact_uri,
        "emailed": emailed,
        "status": "ok",
    }


def collect_due_report_jobs() -> list[tuple[str, str]]:
    """Find scheduled reports whose next_run_at <= now across all tenants."""
    now = datetime.now(UTC)
    with SyncSessionLocal() as session:
        session.execute(text("SELECT set_config('app.bypass_rls', 'on', true)"))
        due = session.scalars(
            select(Report).where(
                Report.next_run_at.is_not(None),
                Report.next_run_at <= now,
            )
        ).all()
        return [(str(r.id), str(r.company_id)) for r in due]
