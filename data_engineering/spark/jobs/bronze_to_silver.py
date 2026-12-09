from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import pandas as pd
from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F
from pyspark.sql.types import NumericType, StringType


@dataclass
class SilverTransformResult:
    records_in: int
    records_out: int
    records_dropped: int
    quality_score: float
    silver_columns: list[dict[str, Any]]
    silver_uri: str


def normalize_column_name(raw_name: str, seen: set[str]) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "_", raw_name.strip().lower()).strip("_")
    if not cleaned:
        cleaned = "col"
    candidate = cleaned
    idx = 2
    while candidate in seen:
        candidate = f"{cleaned}_{idx}"
        idx += 1
    seen.add(candidate)
    return candidate


def _read_bronze_dataframe(
    spark: SparkSession,
    input_path: str,
    file_format: str,
) -> DataFrame:
    fmt = file_format.upper()
    if fmt == "CSV":
        return (
            spark.read.option("header", "true")
            .option("inferSchema", "true")
            .option("mode", "PERMISSIVE")
            .csv(input_path)
        )
    if fmt == "JSON":
        df = spark.read.option("multiline", "true").json(input_path)
        if "_corrupt_record" in df.columns:
            df = spark.read.json(input_path)
        return df
    if fmt == "XLSX":
        pdf = pd.read_excel(input_path, engine="openpyxl")
        return spark.createDataFrame(pdf)
    raise ValueError(f"Unsupported format for Spark batch processing: {file_format}")


def run_bronze_to_silver(
    spark: SparkSession,
    input_path: str,
    output_silver_path: str,
    file_format: str,
    company_id: str,
    dataset_id: str,
    missing_strategy: str = "auto",
    deduplicate: bool = True,
) -> SilverTransformResult:
    """Clean, deduplicate, impute missing values, score quality, and write partitioned Silver Parquet."""
    df = _read_bronze_dataframe(spark, input_path, file_format)

    # 1. Normalize column names cleanly
    seen_cols: set[str] = set()
    rename_map = [(col, normalize_column_name(col, seen_cols)) for col in df.columns]
    for old_name, new_name in rename_map:
        if old_name != new_name:
            df = df.withColumnRenamed(old_name, new_name)

    records_in = df.count()

    # 2. Drop all-null rows
    df = df.dropna(how="all")

    # 3. Trim string whitespace
    for field in df.schema.fields:
        if isinstance(field.dataType, StringType):
            df = df.withColumn(field.name, F.trim(F.col(field.name)))

    # 4. Deduplicate rows
    if deduplicate:
        df = df.dropDuplicates()

    # 5. Handle missing values
    if missing_strategy == "drop":
        df = df.dropna(how="any")
    elif missing_strategy == "auto":
        for field in df.schema.fields:
            if isinstance(field.dataType, NumericType):
                quantiles = df.approxQuantile(field.name, [0.5], 0.05)
                fill_val = float(quantiles[0]) if quantiles else 0.0
                df = df.na.fill({field.name: fill_val})
            elif isinstance(field.dataType, StringType):
                # Do not fabricate IDs; fill descriptive categorical attributes
                if not field.name.endswith("_id") and field.name != "id":
                    df = df.na.fill({field.name: "Unknown"})

    df = df.cache()
    records_out = df.count()
    records_dropped = max(0, records_in - records_out)

    # 6. Compute post-cleaning column profiles & Silver Quality Score
    data_columns = list(df.columns)
    total_nulls = 0
    silver_columns: list[dict[str, Any]] = []
    if records_out > 0:
        null_exprs = [
            F.sum(F.when(F.col(c).isNull(), 1).otherwise(0)).alias(c)
            for c in data_columns
        ]
        null_row = df.agg(*null_exprs).collect()[0].asDict()
        for field in df.schema.fields:
            n_count = int(null_row.get(field.name) or 0)
            total_nulls += n_count
            silver_columns.append(
                {
                    "name": field.name,
                    "dtype": field.dataType.simpleString(),
                    "null_count": n_count,
                    "null_pct": round((n_count / records_out) * 100, 2),
                }
            )

    total_cells = max(1, records_out * max(1, len(data_columns)))
    completeness = 1.0 - (total_nulls / total_cells)
    retention = (records_out / max(1, records_in)) if records_in > 0 else 1.0
    quality_score = round((0.75 * completeness + 0.25 * min(1.0, retention)) * 100, 2)

    # 7. Append partition metadata & write partitioned Snappy Parquet
    year_month = datetime.now(UTC).strftime("%Y-%m")
    df_out = (
        df.withColumn("_company_id", F.lit(company_id))
        .withColumn("_dataset_id", F.lit(dataset_id))
        .withColumn("_ingested_year_month", F.lit(year_month))
    )
    df_out.write.mode("overwrite").partitionBy("_ingested_year_month").parquet(output_silver_path)
    df.unpersist()

    return SilverTransformResult(
        records_in=records_in,
        records_out=records_out,
        records_dropped=records_dropped,
        quality_score=quality_score,
        silver_columns=silver_columns,
        silver_uri=output_silver_path,
    )
