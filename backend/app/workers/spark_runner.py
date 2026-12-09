from __future__ import annotations

import logging
import sys
import tempfile
import time
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.core.storage import ensure_bucket_exists, get_s3_client, parse_s3a_uri
from app.models import AnalyticsResult, Dataset, Notification, ProcessingJob
from app.models.enums import (
    AnalysisType,
    DatasetStatus,
    JobStatus,
    NotificationCategory,
    NotificationSeverity,
)

# Ensure repo root is on sys.path so `data_engineering` imports cleanly from backend/
REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from data_engineering.spark.jobs.bronze_to_silver import run_bronze_to_silver  # noqa: E402
from data_engineering.spark.jobs.silver_to_gold import run_silver_to_gold  # noqa: E402
from data_engineering.spark.session import create_spark_session, has_s3a_support  # noqa: E402

logger = logging.getLogger(__name__)

sync_engine = create_engine(
    settings.effective_sync_database_url,
    pool_pre_ping=True,
)
SyncSessionLocal = sessionmaker(bind=sync_engine, autoflush=False, expire_on_commit=False)


def _upload_directory_to_minio(local_dir: Path, bucket: str, prefix: str) -> str:
    client = get_s3_client()
    clean_prefix = prefix.strip("/")
    for file_path in local_dir.rglob("*"):
        if file_path.is_file():
            rel = file_path.relative_to(local_dir).as_posix()
            key = f"{clean_prefix}/{rel}"
            client.upload_file(str(file_path), bucket, key)
    return f"s3a://{bucket}/{clean_prefix}"


@contextmanager
def tenant_sync_session(company_id: str):
    """Open a sync SQLAlchemy transaction bound to a single tenant via PostgreSQL RLS."""
    with SyncSessionLocal() as session:
        session.execute(
            text("SELECT set_config('app.current_company_id', :cid, true)"),
            {"cid": str(UUID(company_id))},
        )
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise


def execute_spark_batch_pipeline(
    job_id: str,
    company_id: str,
    dataset_id: str,
    missing_strategy: str = "auto",
    deduplicate: bool = True,
) -> dict[str, object]:
    """Run Bronze -> Silver -> Gold PySpark batch pipeline and update Postgres telemetry."""
    start_ts = time.perf_counter()
    started_at = datetime.now(UTC)

    with tenant_sync_session(company_id) as session:
        job = session.scalar(select(ProcessingJob).where(ProcessingJob.id == UUID(job_id)))
        dataset = session.scalar(select(Dataset).where(Dataset.id == UUID(dataset_id)))
        if job is None or dataset is None:
            raise ValueError("ProcessingJob or Dataset not found for tenant.")
        if job.status == JobStatus.CANCELLED:
            return {"status": "cancelled"}

        job.status = JobStatus.RUNNING
        job.started_at = started_at
        dataset.status = DatasetStatus.PROCESSING

        raw_uri = dataset.raw_uri
        file_format = dataset.file_format
        dataset_name = dataset.name
        is_simulated = dataset.is_simulated

    spark = None
    try:
        spark = create_spark_session(
            app_name=f"Batch-{dataset_id[:8]}",
            minio_endpoint=settings.MINIO_ENDPOINT,
            minio_access_key=settings.MINIO_ROOT_USER,
            minio_secret_key=settings.MINIO_ROOT_PASSWORD,
            minio_use_ssl=settings.MINIO_USE_SSL,
        )

        bucket = ensure_bucket_exists(settings.MINIO_BUCKET)
        silver_prefix = f"silver/company_{company_id}/dataset_{dataset_id}"
        gold_prefix = f"gold/company_{company_id}/dataset_{dataset_id}"

        if has_s3a_support():
            io_mode = "s3a_native"
            silver_uri = f"s3a://{bucket}/{silver_prefix}"
            gold_uri = f"s3a://{bucket}/{gold_prefix}"
            silver_res = run_bronze_to_silver(
                spark=spark,
                input_path=raw_uri,
                output_silver_path=silver_uri,
                file_format=file_format,
                company_id=company_id,
                dataset_id=dataset_id,
                missing_strategy=missing_strategy,
                deduplicate=deduplicate,
            )
            gold_res = run_silver_to_gold(
                spark=spark,
                silver_path=silver_uri,
                output_gold_path=gold_uri,
            )
        else:
            io_mode = "staged_s3"
            raw_bucket, raw_key = parse_s3a_uri(raw_uri)
            with tempfile.TemporaryDirectory() as tmpdir:
                tmp_path = Path(tmpdir)
                local_raw = tmp_path / Path(raw_key).name
                local_silver = tmp_path / "silver"
                local_gold = tmp_path / "gold"

                get_s3_client().download_file(raw_bucket, raw_key, str(local_raw))
                silver_res = run_bronze_to_silver(
                    spark=spark,
                    input_path=str(local_raw),
                    output_silver_path=str(local_silver),
                    file_format=file_format,
                    company_id=company_id,
                    dataset_id=dataset_id,
                    missing_strategy=missing_strategy,
                    deduplicate=deduplicate,
                )
                gold_res = run_silver_to_gold(
                    spark=spark,
                    silver_path=str(local_silver),
                    output_gold_path=str(local_gold),
                )
                silver_uri = _upload_directory_to_minio(local_silver, bucket, silver_prefix)
                gold_uri = _upload_directory_to_minio(local_gold, bucket, gold_prefix)

        duration_ms = int((time.perf_counter() - start_ts) * 1000)
        completed_at = datetime.now(UTC)

        with tenant_sync_session(company_id) as session:
            job = session.scalar(select(ProcessingJob).where(ProcessingJob.id == UUID(job_id)))
            dataset = session.scalar(select(Dataset).where(Dataset.id == UUID(dataset_id)))
            assert job is not None and dataset is not None

            job.status = JobStatus.SUCCEEDED
            job.records_in = silver_res.records_in
            job.records_out = silver_res.records_out
            job.records_dropped = silver_res.records_dropped
            job.duration_ms = duration_ms
            job.completed_at = completed_at

            dataset.silver_uri = silver_uri
            dataset.gold_uri = gold_uri
            dataset.row_count = silver_res.records_out
            dataset.column_count = len(silver_res.silver_columns)
            dataset.quality_score = silver_res.quality_score
            dataset.schema_json = {
                "columns": silver_res.silver_columns,
                "duplicate_rows": silver_res.records_dropped,
            }
            dataset.status = DatasetStatus.READY

            session.add(
                AnalyticsResult(
                    company_id=UUID(company_id),
                    dataset_id=UUID(dataset_id),
                    analysis_type=AnalysisType.DESCRIPTIVE,
                    metrics_json={
                        "io_mode": io_mode,
                        "numeric_summary": gold_res.numeric_summary,
                        "dimension_breakdown": gold_res.dimension_breakdown,
                        "records_processed": silver_res.records_out,
                    },
                )
            )
            session.add(
                Notification(
                    company_id=UUID(company_id),
                    severity=NotificationSeverity.INFO,
                    category=NotificationCategory.JOB,
                    title=f"PySpark batch completed: {dataset_name}",
                    message=(
                        f"Processed {silver_res.records_out} rows "
                        f"({silver_res.records_dropped} dropped) with quality score {silver_res.quality_score}%."
                    ),
                    is_simulated=is_simulated,
                )
            )

        return {
            "status": "succeeded",
            "records_in": silver_res.records_in,
            "records_out": silver_res.records_out,
            "quality_score": silver_res.quality_score,
            "io_mode": io_mode,
        }

    except Exception as exc:
        logger.exception("Spark batch pipeline failed for job=%s", job_id)
        duration_ms = int((time.perf_counter() - start_ts) * 1000)
        with tenant_sync_session(company_id) as session:
            job = session.scalar(select(ProcessingJob).where(ProcessingJob.id == UUID(job_id)))
            dataset = session.scalar(select(Dataset).where(Dataset.id == UUID(dataset_id)))
            if job is not None:
                job.status = JobStatus.FAILED
                job.error_message = str(exc)[:1000]
                job.duration_ms = duration_ms
                job.completed_at = datetime.now(UTC)
            if dataset is not None:
                dataset.status = DatasetStatus.FAILED
            session.add(
                Notification(
                    company_id=UUID(company_id),
                    severity=NotificationSeverity.CRITICAL,
                    category=NotificationCategory.JOB,
                    title=f"PySpark batch failed: {dataset_name}",
                    message=str(exc)[:500],
                    is_simulated=is_simulated,
                )
            )
        raise
    finally:
        if spark is not None:
            try:
                spark.stop()
            except Exception:
                pass
