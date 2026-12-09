from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthenticatedContext, get_tenant_db, require_permissions
from app.core.email import send_report_email_sync
from app.core.storage import delete_object, download_bytes, upload_bytes
from app.models import (
    AnalyticsResult,
    Company,
    Dataset,
    MLModel,
    Notification,
    ProcessingJob,
    Report,
)
from app.models.enums import (
    NotificationCategory,
    NotificationSeverity,
    ReportFormat,
)
from app.schemas.common import APIResponse, ok
from app.schemas.reports import ReportCreateRequest, ReportSummary
from app.services.audit import record_audit_log
from app.services.reporting.excel_generator import render_xlsx_report
from app.services.reporting.pdf_generator import render_pdf_report
from app.services.reporting.report_runner import (
    compute_next_run,
    execute_report_generation,
    resolve_cron_expression,
)
from app.services.reporting.summary_builder import assemble_executive_summary
from app.workers.tasks import run_report_generation_task

router = APIRouter(prefix="/reports", tags=["Automated Reporting"])


def _to_report_summary(r: Report) -> ReportSummary:
    return ReportSummary(
        id=r.id,
        company_id=r.company_id,
        title=r.title,
        report_type=r.report_type,
        format=r.format,
        cron_expression=r.cron_expression,
        recipient_emails=list(r.recipient_emails or []),
        artifact_uri=r.artifact_uri,
        status=r.status,
        last_run_at=r.last_run_at,
        next_run_at=r.next_run_at,
        created_at=r.created_at,
    )


async def _collect_summary_async(
    db: AsyncSession,
    company_id: UUID,
    report_title: str,
    report_type: str,
) -> dict[str, Any]:
    company = await db.scalar(select(Company).where(Company.id == company_id))
    datasets = (
        await db.scalars(
            select(Dataset)
            .where(Dataset.company_id == company_id)
            .order_by(Dataset.created_at.desc())
            .limit(20)
        )
    ).all()
    jobs = (
        await db.scalars(
            select(ProcessingJob)
            .where(ProcessingJob.company_id == company_id)
            .order_by(ProcessingJob.created_at.desc())
            .limit(20)
        )
    ).all()
    models = (
        await db.scalars(
            select(MLModel)
            .where(MLModel.company_id == company_id)
            .order_by(MLModel.created_at.desc())
            .limit(10)
        )
    ).all()
    anomalies = (
        await db.scalars(
            select(Notification)
            .where(
                Notification.company_id == company_id,
                Notification.category == NotificationCategory.ANOMALY,
            )
            .order_by(Notification.created_at.desc())
            .limit(10)
        )
    ).all()
    analytics_rows = (
        await db.scalars(
            select(AnalyticsResult)
            .where(AnalyticsResult.company_id == company_id)
            .order_by(AnalyticsResult.created_at.desc())
            .limit(10)
        )
    ).all()

    return assemble_executive_summary(
        report_title=report_title,
        report_type=report_type,
        company=company,
        datasets=list(datasets),
        jobs=list(jobs),
        models=list(models),
        anomalies=list(anomalies),
        analytics_rows=list(analytics_rows),
    )


@router.get("", response_model=APIResponse[list[ReportSummary]])
async def list_reports(
    ctx: AuthenticatedContext = Depends(require_permissions("report:read")),
    db: AsyncSession = Depends(get_tenant_db),
) -> APIResponse[list[ReportSummary]]:
    rows = (
        await db.scalars(
            select(Report)
            .where(Report.company_id == ctx.company.id)
            .order_by(Report.created_at.desc())
        )
    ).all()
    return ok([_to_report_summary(r) for r in rows])


@router.post("/generate", response_model=APIResponse[ReportSummary], status_code=201)
async def create_or_generate_report(
    request: Request,
    payload: ReportCreateRequest,
    ctx: AuthenticatedContext = Depends(require_permissions("report:manage")),
    db: AsyncSession = Depends(get_tenant_db),
) -> APIResponse[ReportSummary]:
    cron_expr = resolve_cron_expression(payload.report_type.value, payload.cron_expression)
    next_run = compute_next_run(cron_expr)
    recipients = [str(e) for e in payload.recipient_emails]

    report = Report(
        company_id=ctx.company.id,
        created_by=ctx.user.id,
        title=payload.title.strip(),
        report_type=payload.report_type,
        format=payload.format,
        cron_expression=cron_expr,
        recipient_emails=recipients,
        status="scheduled" if cron_expr else "pending",
        next_run_at=next_run,
    )
    db.add(report)
    await db.flush()

    if payload.run_now:
        summary = await _collect_summary_async(
            db, ctx.company.id, report.title, report.report_type.value
        )
        is_pdf = report.format == ReportFormat.PDF
        file_bytes = await asyncio.to_thread(
            render_pdf_report if is_pdf else render_xlsx_report, summary
        )
        ext = "pdf" if is_pdf else "xlsx"
        mime = (
            "application/pdf"
            if is_pdf
            else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
        key = f"reports/company_{ctx.company.id}/{report.id}.{ext}"
        artifact_uri = await upload_bytes(key, file_bytes, mime)

        now = datetime.now(UTC)
        report.artifact_uri = artifact_uri
        report.last_run_at = now
        report.next_run_at = compute_next_run(cron_expr, now)
        report.status = "scheduled" if cron_expr else "ready"

        emailed = await asyncio.to_thread(
            send_report_email_sync,
            recipients,
            report.title,
            str(summary["company_name"]),
            f"report_{str(report.id)[:8]}.{ext}",
            file_bytes,
            is_pdf,
        )

        db.add(
            Notification(
                company_id=ctx.company.id,
                user_id=ctx.user.id,
                severity=NotificationSeverity.INFO,
                category=NotificationCategory.REPORT,
                title=f"Report ready: {report.title}",
                message=f"Generated {ext.upper()} report." + (" Emailed recipients." if emailed else ""),
                is_read=False,
                is_simulated=False,
            )
        )

    await record_audit_log(
        db,
        action="report.created",
        resource_type="reports",
        company_id=ctx.company.id,
        user_id=ctx.user.id,
        resource_id=str(report.id),
        details={"type": payload.report_type.value, "format": payload.format.value},
        request=request,
    )
    return ok(_to_report_summary(report))


@router.post("/{report_id}/run", response_model=APIResponse[dict[str, str]], status_code=202)
async def trigger_report_run(
    report_id: UUID,
    background_tasks: BackgroundTasks,
    ctx: AuthenticatedContext = Depends(require_permissions("report:manage")),
    db: AsyncSession = Depends(get_tenant_db),
) -> APIResponse[dict[str, str]]:
    report = await db.scalar(
        select(Report).where(Report.id == report_id, Report.company_id == ctx.company.id)
    )
    if report is None:
        raise HTTPException(status_code=404, detail="Report not found.")

    try:
        run_report_generation_task.delay(str(report.id), str(ctx.company.id))
    except Exception:
        background_tasks.add_task(
            execute_report_generation, str(report.id), str(ctx.company.id)
        )

    return ok({"message": f"Triggered report generation for '{report.title}'."})


@router.get("/{report_id}/download")
async def download_report(
    report_id: UUID,
    ctx: AuthenticatedContext = Depends(require_permissions("report:read")),
    db: AsyncSession = Depends(get_tenant_db),
) -> Response:
    report = await db.scalar(
        select(Report).where(Report.id == report_id, Report.company_id == ctx.company.id)
    )
    if report is None:
        raise HTTPException(status_code=404, detail="Report not found.")
    if not report.artifact_uri:
        raise HTTPException(status_code=404, detail="Report has not been generated yet.")

    raw_bytes = await download_bytes(report.artifact_uri)
    is_pdf = report.format == ReportFormat.PDF
    ext = "pdf" if is_pdf else "xlsx"
    media_type = (
        "application/pdf"
        if is_pdf
        else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    return Response(
        content=raw_bytes,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="report_{str(report.id)[:8]}.{ext}"'},
    )


@router.delete("/{report_id}", response_model=APIResponse[dict[str, str]])
async def delete_report(
    report_id: UUID,
    request: Request,
    ctx: AuthenticatedContext = Depends(require_permissions("report:manage")),
    db: AsyncSession = Depends(get_tenant_db),
) -> APIResponse[dict[str, str]]:
    report = await db.scalar(
        select(Report).where(Report.id == report_id, Report.company_id == ctx.company.id)
    )
    if report is None:
        raise HTTPException(status_code=404, detail="Report not found.")

    uri = report.artifact_uri
    await record_audit_log(
        db,
        action="report.deleted",
        resource_type="reports",
        company_id=ctx.company.id,
        user_id=ctx.user.id,
        resource_id=str(report.id),
        request=request,
    )
    await db.delete(report)
    if uri:
        try:
            await delete_object(uri)
        except Exception:
            pass
    return ok({"message": "Report schedule removed."})
