from __future__ import annotations

import shutil
import sys
from pathlib import Path

import httpx
import pytest

from app.main import app
from app.schemas.jobs import JobTriggerRequest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def test_column_normalization_and_job_schema() -> None:
    from data_engineering.spark.jobs.bronze_to_silver import normalize_column_name

    seen: set[str] = set()
    assert normalize_column_name(" Net Revenue ($) ", seen) == "net_revenue"
    assert normalize_column_name("Net Revenue", seen) == "net_revenue_2"
    assert normalize_column_name("___", seen) == "col"

    req = JobTriggerRequest(missing_strategy="auto", deduplicate=True)
    assert req.missing_strategy == "auto"


@pytest.mark.asyncio
async def test_jobs_endpoints_require_authentication() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        res = await client.get("/api/v1/jobs")
        assert res.status_code == 401


def test_pyspark_medallion_pipeline_end_to_end(tmp_path: Path) -> None:
    pytest.importorskip("pyspark")
    if shutil.which("java") is None:
        pytest.skip("Java runtime not available on host; run inside Spark Docker container.")

    from data_engineering.spark.jobs.bronze_to_silver import run_bronze_to_silver
    from data_engineering.spark.jobs.silver_to_gold import run_silver_to_gold
    from data_engineering.spark.session import create_spark_session

    spark = create_spark_session(app_name="TestMedallion", master="local[2]")
    try:
        sample_csv = REPO_ROOT / "datasets" / "sample_retail_sales.csv"
        silver_dir = tmp_path / "silver"
        gold_dir = tmp_path / "gold"

        silver = run_bronze_to_silver(
            spark=spark,
            input_path=str(sample_csv),
            output_silver_path=str(silver_dir),
            file_format="CSV",
            company_id="comp-test",
            dataset_id="ds-test",
            missing_strategy="auto",
            deduplicate=True,
        )
        assert silver.records_in == 29
        assert silver.records_out == 28  # 1 exact duplicate removed
        assert silver.records_dropped == 1
        assert silver.quality_score > 90.0

        gold = run_silver_to_gold(
            spark=spark,
            silver_path=str(silver_dir),
            output_gold_path=str(gold_dir),
        )
        assert gold.row_count == 28
        assert "net_revenue" in gold.numeric_summary
        assert gold.numeric_summary["net_revenue"]["sum"] > 20000
    finally:
        spark.stop()
