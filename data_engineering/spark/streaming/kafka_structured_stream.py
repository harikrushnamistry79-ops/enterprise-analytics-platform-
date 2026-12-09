from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from uuid import UUID

import redis
from pyspark.sql import DataFrame
from pyspark.sql import functions as F
from pyspark.sql.types import BooleanType, DoubleType, IntegerType, StringType, StructField, StructType
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

REPO_ROOT = Path(__file__).resolve().parents[3]
BACKEND_DIR = REPO_ROOT / "backend"
for path_entry in (str(REPO_ROOT), str(BACKEND_DIR)):
    if path_entry not in sys.path:
        sys.path.insert(0, path_entry)

from app.core.config import settings  # noqa: E402
from app.models import Notification  # noqa: E402
from app.models.enums import NotificationCategory, NotificationSeverity  # noqa: E402
from data_engineering.spark.session import create_spark_session  # noqa: E402

EVENT_SCHEMA = StructType(
    [
        StructField("event_id", StringType(), True),
        StructField("company_id", StringType(), True),
        StructField("event_type", StringType(), True),
        StructField("department", StringType(), True),
        StructField("amount", DoubleType(), True),
        StructField("velocity_1h", IntegerType(), True),
        StructField("timestamp", StringType(), True),
        StructField("summary", StringType(), True),
        StructField("is_simulated", BooleanType(), True),
    ]
)

ANOMALY_AMOUNT_THRESHOLD = float(os.getenv("ANOMALY_AMOUNT_THRESHOLD", "10000"))
ANOMALY_VELOCITY_THRESHOLD = int(os.getenv("ANOMALY_VELOCITY_THRESHOLD", "8"))


def _build_redis_client() -> redis.Redis:
    return redis.Redis.from_url(settings.effective_redis_url, decode_responses=True)


_sync_engine = create_engine(settings.effective_sync_database_url, pool_pre_ping=True)
_SyncSession = sessionmaker(bind=_sync_engine, autoflush=False)


def process_micro_batch(batch_df: DataFrame, batch_id: int) -> None:
    """Persist anomaly alerts to Postgres and fan out live events via Redis Pub/Sub."""
    rows = batch_df.collect()
    if not rows:
        return

    r = _build_redis_client()
    grouped_anomalies: dict[str, list[dict[str, object]]] = {}

    for row in rows:
        data = row.asDict()
        company_id = str(data.get("company_id") or "")
        if not company_id:
            continue

        is_flagged = bool(data.get("is_flagged"))
        payload = {
            "id": data.get("event_id"),
            "timestamp": data.get("timestamp"),
            "companyId": company_id,
            "eventType": data.get("event_type") or "order",
            "department": data.get("department") or "General",
            "amount": float(data.get("amount") or 0.0),
            "status": "flagged" if is_flagged else "normal",
            "summary": data.get("summary") or "",
            "isSimulated": bool(data.get("is_simulated", False)),
            "batchId": batch_id,
        }
        serialized = json.dumps(payload)

        # Publish to WebSocket Pub/Sub channel and append to rolling Redis buffer
        r.publish(f"ws:channel:company:{company_id}", serialized)
        r.lpush(f"stream:events:company:{company_id}", serialized)
        r.ltrim(f"stream:events:company:{company_id}", 0, 99)

        kpi_key = f"stream:kpi:company:{company_id}"
        r.hincrby(kpi_key, "total_events", 1)
        r.hincrbyfloat(kpi_key, "total_amount", payload["amount"])
        if is_flagged:
            r.hincrby(kpi_key, "anomaly_count", 1)
            grouped_anomalies.setdefault(company_id, []).append(payload)

    for company_id, alerts in grouped_anomalies.items():
        try:
            cid = str(UUID(company_id))
        except ValueError:
            continue
        with _SyncSession() as session:
            session.execute(
                text("SELECT set_config('app.current_company_id', :cid, true)"),
                {"cid": cid},
            )
            for alert in alerts:
                session.add(
                    Notification(
                        company_id=UUID(cid),
                        severity=NotificationSeverity.CRITICAL,
                        category=NotificationCategory.ANOMALY,
                        title=f"Streaming anomaly in {alert['department']}",
                        message=str(alert["summary"]),
                        is_read=False,
                        is_simulated=bool(alert["isSimulated"]),
                    )
                )
            session.commit()


def run_streaming_pipeline() -> None:
    spark = create_spark_session(app_name="EnterpriseKafkaStreaming")
    spark.sparkContext.setLogLevel("WARN")

    kafka_servers = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
    topic = os.getenv("KAFKA_EVENTS_TOPIC", "tenant.events")
    checkpoint_dir = os.getenv("SPARK_STREAM_CHECKPOINT", "/tmp/spark-checkpoints/tenant-events")

    raw_stream = (
        spark.readStream.format("kafka")
        .option("kafka.bootstrap.servers", kafka_servers)
        .option("subscribe", topic)
        .option("startingOffsets", "latest")
        .option("failOnDataLoss", "false")
        .load()
    )

    parsed_stream = (
        raw_stream.selectExpr("CAST(value AS STRING) AS json_str")
        .select(F.from_json(F.col("json_str"), EVENT_SCHEMA).alias("evt"))
        .select("evt.*")
        .filter(F.col("company_id").isNotNull())
        .withColumn(
            "is_flagged",
            (F.col("amount") >= F.lit(ANOMALY_AMOUNT_THRESHOLD))
            | (F.col("velocity_1h") >= F.lit(ANOMALY_VELOCITY_THRESHOLD))
            | (F.col("event_type") == F.lit("anomaly")),
        )
    )

    query = (
        parsed_stream.writeStream.outputMode("append")
        .foreachBatch(process_micro_batch)
        .trigger(processingTime="5 seconds")
        .option("checkpointLocation", checkpoint_dir)
        .start()
    )
    query.awaitTermination()


if __name__ == "__main__":
    run_streaming_pipeline()
