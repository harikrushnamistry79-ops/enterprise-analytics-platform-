from __future__ import annotations

import json
from pathlib import Path

import httpx
import pandas as pd
import pytest

from app.main import app
from app.services.analytics.engine import (
    compute_comparative_and_prescriptive,
    compute_correlation_analysis,
    compute_descriptive_stats,
    compute_diagnostic_analysis,
    compute_trend_and_predictive,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_analytics_engine_on_sample_retail_sales() -> None:
    df = pd.read_csv(REPO_ROOT / "datasets" / "sample_retail_sales.csv")

    desc = compute_descriptive_stats(df)
    assert desc["row_count"] == 29
    assert "net_revenue" in desc["numeric_stats"]
    assert desc["numeric_stats"]["net_revenue"]["mean"] > 0

    corr = compute_correlation_analysis(df)
    assert "net_revenue" in corr["columns"]
    assert len(corr["top_pairs"]) > 0
    assert len(corr["scatter_points"]) > 0

    diag = compute_diagnostic_analysis(df)
    assert len(diag["null_hotspots"]) >= 1
    assert len(diag["drivers"]) >= 1

    trend = compute_trend_and_predictive(df, horizon=3)
    assert trend["date_column"] == "order_date"
    assert trend["metric_column"] == "net_revenue"
    # 3 historical months (2026-10, 2026-11, 2026-12) + 3 forecast periods
    assert len(trend["historical_and_forecast"]) == 6

    comp = compute_comparative_and_prescriptive(df, desc, diag, corr)
    assert comp["group_column"] == "department"
    assert len(comp["groups"]) >= 2
    assert len(comp["recommendations"]) >= 1

    # Verify JSON-safe serialization
    json.dumps({"desc": desc, "corr": corr, "diag": diag, "trend": trend, "comp": comp})


@pytest.mark.asyncio
async def test_analytics_endpoints_require_authentication() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        dash_res = await client.get("/api/v1/analytics/dashboard")
        assert dash_res.status_code == 401
