from __future__ import annotations

import os
from pathlib import Path

from pyspark.sql import SparkSession

SPARK_JARS_DIR = Path("/opt/spark-jars")


def discover_spark_jars() -> list[str]:
    if not SPARK_JARS_DIR.exists():
        return []
    return sorted(str(p) for p in SPARK_JARS_DIR.glob("*.jar"))


def has_s3a_support() -> bool:
    return (SPARK_JARS_DIR / "hadoop-aws.jar").exists()


def create_spark_session(
    app_name: str | None = None,
    master: str | None = None,
    minio_endpoint: str | None = None,
    minio_access_key: str | None = None,
    minio_secret_key: str | None = None,
    minio_use_ssl: bool = False,
) -> SparkSession:
    """Create a tuned SparkSession with AQE, Snappy Parquet, and optional S3A MinIO config."""
    builder = (
        SparkSession.builder.appName(
            app_name or os.getenv("SPARK_APP_NAME", "EnterpriseAnalyticsSpark")
        )
        .master(master or os.getenv("SPARK_MASTER", "local[*]"))
        .config("spark.sql.adaptive.enabled", "true")
        .config("spark.sql.adaptive.coalescePartitions.enabled", "true")
        .config("spark.sql.adaptive.skewJoin.enabled", "true")
        .config("spark.serializer", "org.apache.spark.serializer.KryoSerializer")
        .config("spark.sql.parquet.compression.codec", "snappy")
        .config("spark.sql.shuffle.partitions", os.getenv("SPARK_SHUFFLE_PARTITIONS", "8"))
        .config("spark.ui.enabled", "false")
    )

    jars = discover_spark_jars()
    if jars:
        builder = builder.config("spark.jars", ",".join(jars))

    endpoint = minio_endpoint or os.getenv("MINIO_ENDPOINT", "localhost:9000")
    access_key = minio_access_key or os.getenv("MINIO_ROOT_USER", "minioadmin")
    secret_key = minio_secret_key or os.getenv("MINIO_ROOT_PASSWORD", "minio_dev_password")

    builder = (
        builder.config("spark.hadoop.fs.s3a.endpoint", f"{'https' if minio_use_ssl else 'http'}://{endpoint}")
        .config("spark.hadoop.fs.s3a.access.key", access_key)
        .config("spark.hadoop.fs.s3a.secret.key", secret_key)
        .config("spark.hadoop.fs.s3a.path.style.access", "true")
        .config("spark.hadoop.fs.s3a.connection.ssl.enabled", str(minio_use_ssl).lower())
        .config("spark.hadoop.fs.s3a.impl", "org.apache.hadoop.fs.s3a.S3AFileSystem")
    )

    return builder.getOrCreate()
