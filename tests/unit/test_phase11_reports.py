from __future__ import annotations

import io
from datetime import UTC, datetime

import httpx
import openpyxl
import pytest
from fastapi import HTTPException

from app.main import app
from app.services.reporting.excel_generator import render_xlsx_report
from app.services.reporting.pdf_generator import render_pdf_report
from app.services.reporting.report_runner import compute_next_run, resolve_cron_expression


def _sample_summary() -> dict:
    return {
        "report_title": "Monthly Performance Summary",
        "report_type": "monthly",
        "company_name": "Apex Retail Demo Corp",
        "industry": "retail_ecommerce",
        "generated_at": "2026-12-09 23:00 UTC",
        "kpis": {
            "total_datasets": 3,
            "total_records_processed": 120000,
            "avg_data_quality_score": 95.4,
            "succeeded_jobs": 6,
            "active_ml_models": 2,
            "anomaly_alerts": 1,
            "business_revenue": 489000.0,
        },
        "datasets": [
            {
                "name": "sample_retail_sales.csv",
                "department": "Sales",
                "format": "CSV",
                "rows": 28,
                "quality_score": 96.4,
                "status": "ready",
            }
        ],
        "ml_models": [
            {
                "name": "Q1 Sales Forecaster",
                "task": "sales_forecast",
                "algorithm": "XGBoost Regressor",
                "version": 1,
                "active": True,
            }
        ],
        "anomalies": [
            {
                "title": "Streaming anomaly in Risk",
                "severity": "critical",
                "message": "High velocity transaction burst",
                "simulated": True,
            }
        ],
    }


def test_pdf_and_xlsx_report_generation() -> None:
    summary = _sample_summary()

    pdf_bytes = render_pdf_report(summary)
    assert pdf_bytes.startswith(b"%PDF-")
    assert len(pdf_bytes) > 500

    xlsx_bytes = render_xlsx_report(summary)
    wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes))
    assert wb.sheetnames == ["Executive Summary", "Datasets", "ML Models & Alerts"]
    assert wb["Datasets"]["A2"].value == "sample_retail_sales.csv"


def test_cron_expression_resolution_and_next_run() -> None:
    assert resolve_cron_expression("daily", None) == "0 8 * * *"
    assert resolve_cron_expression("weekly", None) == "0 9 * * 1"
    assert resolve_cron_expression("monthly", None) == "0 8 1 * *"
    assert resolve_cron_expression("adhoc", None) is None

    next_dt = compute_next_run("0 8 * * *", datetime(2026, 12, 9, 7, 0, tzinfo=UTC))
    assert next_dt is not None
    assert next_dt.hour == 8

    with pytest.raises(HTTPException) as exc:
        resolve_cron_expression("daily", "not-a-cron")
    assert exc.value.status_code == 400


@pytest.mark.asyncio
async def test_reports_endpoints_require_authentication() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        res = await client.get("/api/v1/reports")
        assert res.status_code == 401
