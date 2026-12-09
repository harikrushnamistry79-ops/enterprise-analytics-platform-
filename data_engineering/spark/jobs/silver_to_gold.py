from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pyspark.sql import SparkSession
from pyspark.sql import functions as F
from pyspark.sql.types import NumericType, StringType


@dataclass
class GoldAggregateResult:
    gold_uri: str
    row_count: int
    numeric_summary: dict[str, dict[str, float]]
    dimension_breakdown: dict[str, list[dict[str, Any]]]


def run_silver_to_gold(
    spark: SparkSession,
    silver_path: str,
    output_gold_path: str,
) -> GoldAggregateResult:
    """Compute Gold KPI aggregates from Silver Parquet and materialize Gold Parquet mart."""
    df = spark.read.parquet(silver_path)
    business_fields = [f for f in df.schema.fields if not f.name.startswith("_")]

    numeric_cols = [f.name for f in business_fields if isinstance(f.dataType, NumericType)]
    dim_cols = [
        f.name
        for f in business_fields
        if isinstance(f.dataType, StringType) and not f.name.endswith("_id") and f.name != "id"
    ]

    row_count = df.count()
    numeric_summary: dict[str, dict[str, float]] = {}

    if row_count > 0 and numeric_cols:
        agg_exprs = []
        for col_name in numeric_cols[:10]:
            agg_exprs.extend(
                [
                    F.sum(F.col(col_name)).alias(f"{col_name}__sum"),
                    F.avg(F.col(col_name)).alias(f"{col_name}__avg"),
                    F.min(F.col(col_name)).alias(f"{col_name}__min"),
                    F.max(F.col(col_name)).alias(f"{col_name}__max"),
                ]
            )
        stats_row = df.agg(*agg_exprs).collect()[0].asDict()
        for col_name in numeric_cols[:10]:
            numeric_summary[col_name] = {
                "sum": round(float(stats_row.get(f"{col_name}__sum") or 0.0), 4),
                "avg": round(float(stats_row.get(f"{col_name}__avg") or 0.0), 4),
                "min": round(float(stats_row.get(f"{col_name}__min") or 0.0), 4),
                "max": round(float(stats_row.get(f"{col_name}__max") or 0.0), 4),
            }

    dimension_breakdown: dict[str, list[dict[str, Any]]] = {}
    primary_metric = numeric_cols[0] if numeric_cols else None

    if dim_cols and row_count > 0:
        lead_dim = dim_cols[0]
        if primary_metric:
            grouped_df = (
                df.groupBy(lead_dim)
                .agg(
                    F.count("*").alias("record_count"),
                    F.sum(F.col(primary_metric)).alias("metric_sum"),
                )
                .orderBy(F.desc("metric_sum"))
                .limit(20)
            )
        else:
            grouped_df = (
                df.groupBy(lead_dim)
                .agg(F.count("*").alias("record_count"))
                .orderBy(F.desc("record_count"))
                .limit(20)
            )

        grouped_df.write.mode("overwrite").parquet(output_gold_path)
        dimension_breakdown[lead_dim] = [
            {
                "value": str(r[lead_dim]),
                "record_count": int(r["record_count"]),
                **(
                    {"metric_sum": round(float(r["metric_sum"] or 0.0), 2)}
                    if primary_metric
                    else {}
                ),
            }
            for r in grouped_df.collect()
        ]
    else:
        df.limit(1000).write.mode("overwrite").parquet(output_gold_path)

    return GoldAggregateResult(
        gold_uri=output_gold_path,
        row_count=row_count,
        numeric_summary=numeric_summary,
        dimension_breakdown=dimension_breakdown,
    )
