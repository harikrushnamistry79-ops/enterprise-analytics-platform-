from __future__ import annotations

import io
from typing import Any

import openpyxl
from openpyxl.styles import Font, PatternFill


def _style_header(ws, row_idx: int = 1) -> None:
    fill = PatternFill(start_color="3730A3", end_color="3730A3", fill_type="solid")
    font = Font(bold=True, color="FFFFFF")
    for cell in ws[row_idx]:
        cell.fill = fill
        cell.font = font


def _auto_fit_columns(ws) -> None:
    for col in ws.columns:
        max_len = 0
        col_letter = col[0].column_letter
        for cell in col:
            val = str(cell.value or "")
            max_len = max(max_len, len(val))
        ws.column_dimensions[col_letter].width = min(48, max(14, max_len + 4))


def render_xlsx_report(summary: dict[str, Any]) -> bytes:
    """Render a multi-sheet executive summary workbook (.xlsx) via OpenPyXL."""
    wb = openpyxl.Workbook()

    # Sheet 1: Executive Summary
    ws_exec = wb.active
    ws_exec.title = "Executive Summary"
    ws_exec.append(["Metric", "Value"])
    _style_header(ws_exec)
    ws_exec.append(["Report Title", summary["report_title"]])
    ws_exec.append(["Company", summary["company_name"]])
    ws_exec.append(["Industry", summary["industry"]])
    ws_exec.append(["Generated At", summary["generated_at"]])
    for k, v in summary["kpis"].items():
        ws_exec.append([k.replace("_", " ").title(), v])
    _auto_fit_columns(ws_exec)

    # Sheet 2: Datasets
    ws_ds = wb.create_sheet("Datasets")
    ws_ds.append(["Name", "Department", "Format", "Rows", "Quality Score", "Status"])
    _style_header(ws_ds)
    for d in summary.get("datasets", []):
        ws_ds.append(
            [
                d["name"],
                d["department"],
                d["format"],
                d["rows"],
                d["quality_score"],
                d["status"],
            ]
        )
    _auto_fit_columns(ws_ds)

    # Sheet 3: ML & Anomalies
    ws_ml = wb.create_sheet("ML Models & Alerts")
    ws_ml.append(["Model / Alert", "Type / Severity", "Algorithm / Message", "Version / Simulated"])
    _style_header(ws_ml)
    for m in summary.get("ml_models", []):
        ws_ml.append([m["name"], m["task"], m["algorithm"], f"v{m['version']}"])
    for a in summary.get("anomalies", []):
        ws_ml.append([a["title"], a["severity"], a["message"], f"simulated={a['simulated']}"])
    _auto_fit_columns(ws_ml)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
