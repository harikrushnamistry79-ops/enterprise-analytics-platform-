from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.services.analytics.engine import (  # noqa: E402
    compute_correlation_analysis,
    compute_descriptive_stats,
    compute_diagnostic_analysis,
    compute_trend_and_predictive,
)
from ml.trainers.pipeline import train_ml_task  # noqa: E402
from scripts.benchmark_synthetic import generate_synthetic_sales_dataframe  # noqa: E402


def test_100k_simulated_rows_analytics_and_ml_performance() -> None:
    df = generate_synthetic_sales_dataframe(100_000)
    assert bool(df["is_simulated"].all()) is True

    t0 = time.perf_counter()
    desc = compute_descriptive_stats(df)
    corr = compute_correlation_analysis(df)
    diag = compute_diagnostic_analysis(df)
    trend = compute_trend_and_predictive(df, horizon=3)
    elapsed = time.perf_counter() - t0

    assert desc["row_count"] == 100_000
    assert len(corr["top_pairs"]) > 0
    assert len(diag["outlier_summary"]) > 0
    assert len(trend["historical_and_forecast"]) >= 3
    assert elapsed < 15.0

    # Verify ML regression training & evaluation on 10k sampled simulated rows
    ml_art = train_ml_task(df.head(10_000), "sales_forecast")
    assert ml_art.metrics["r2"] > 0.85


@pytest.mark.skipif(
    os.getenv("RUN_STRESS_BENCHMARK", "0") != "1",
    reason="Set RUN_STRESS_BENCHMARK=1 to execute 1M-row stress benchmark.",
)
def test_1m_simulated_rows_stress_benchmark() -> None:
    df = generate_synthetic_sales_dataframe(1_000_000)
    desc = compute_descriptive_stats(df)
    assert desc["row_count"] == 1_000_000
