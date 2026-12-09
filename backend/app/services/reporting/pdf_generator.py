from __future__ import annotations

import io
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def _styled_table(rows: list[list[Any]], col_widths: list[int] | None = None) -> Table:
    table = Table(rows, colWidths=col_widths, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#3730a3")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("BOTTOMPADDING", (0, 0), (-1, 0), 8),
                ("TOPPADDING", (0, 0), (-1, 0), 8),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
            ]
        )
    )
    return table


def render_pdf_report(summary: dict[str, Any]) -> bytes:
    """Render an executive business performance summary PDF using ReportLab."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, title=str(summary.get("report_title", "Report")))
    styles = getSampleStyleSheet()
    elements: list[Any] = []

    elements.append(Paragraph(str(summary["report_title"]), styles["Title"]))
    elements.append(
        Paragraph(
            f"Organization: <b>{summary['company_name']}</b> | Industry: {summary['industry']} | "
            f"Cadence: {summary['report_type']} | Generated: {summary['generated_at']}",
            styles["Normal"],
        )
    )
    elements.append(Spacer(1, 16))

    elements.append(Paragraph("Executive KPI Summary", styles["Heading2"]))
    kpis = summary["kpis"]
    kpi_rows = [
        ["Metric", "Value"],
        ["Total Datasets", str(kpis["total_datasets"])],
        ["Total Records Processed", f"{kpis['total_records_processed']:,}"],
        ["Average Data Quality Score", f"{kpis['avg_data_quality_score']}%"],
        ["Completed Spark / Sync Jobs", str(kpis["succeeded_jobs"])],
        ["Active ML Models", str(kpis["active_ml_models"])],
        ["Recent Anomaly Alerts", str(kpis["anomaly_alerts"])],
        ["Aggregated Business Revenue", f"${kpis['business_revenue']:,.2f}"],
    ]
    elements.append(_styled_table(kpi_rows, col_widths=[260, 220]))
    elements.append(Spacer(1, 16))

    elements.append(Paragraph("Dataset Inventory", styles["Heading2"]))
    datasets = summary.get("datasets", [])
    if datasets:
        ds_rows = [["Dataset", "Dept", "Format", "Rows", "Quality", "Status"]]
        for d in datasets[:12]:
            ds_rows.append(
                [
                    str(d["name"])[:28],
                    str(d["department"])[:14],
                    str(d["format"]),
                    f"{int(d['rows']):,}",
                    f"{d['quality_score']}%",
                    str(d["status"]),
                ]
            )
        elements.append(_styled_table(ds_rows, col_widths=[160, 75, 50, 70, 60, 65]))
    else:
        elements.append(Paragraph("No datasets uploaded yet.", styles["Normal"]))
    elements.append(Spacer(1, 16))

    elements.append(Paragraph("Active ML Models & Anomaly Highlights", styles["Heading2"]))
    models = summary.get("ml_models", [])
    if models:
        ml_rows = [["Model", "Task", "Algorithm", "Ver", "Active"]]
        for m in models[:8]:
            ml_rows.append(
                [
                    str(m["name"])[:30],
                    str(m["task"]),
                    str(m["algorithm"])[:22],
                    f"v{m['version']}",
                    "Yes" if m["active"] else "No",
                ]
            )
        elements.append(_styled_table(ml_rows, col_widths=[170, 95, 115, 45, 55]))
    else:
        elements.append(Paragraph("No ML models registered yet.", styles["Normal"]))

    doc.build(elements)
    return buf.getvalue()
