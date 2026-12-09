from __future__ import annotations

import asyncio
import json
import sys
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

from kafka import KafkaProducer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.redis_client import get_redis
from app.models import Notification
from app.models.enums import NotificationCategory, NotificationSeverity

REPO_ROOT = Path(__file__).resolve().parents[4]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from data_engineering.kafka.producer_simulator import build_synthetic_event  # noqa: E402

ANOMALY_AMOUNT_THRESHOLD = 10_000.0
ANOMALY_VELOCITY_THRESHOLD = 8


@dataclass
class StreamDispatchResult:
    accepted_count: int
    flagged_count: int
    transport: str
    events: list[dict[str, Any]]


def is_anomalous_event(event: dict[str, Any]) -> bool:
    amount = float(event.get("amount") or 0.0)
    velocity = int(event.get("velocity_1h") or 0)
    event_type = str(event.get("event_type") or "").lower()
    return (
        amount >= ANOMALY_AMOUNT_THRESHOLD
        or velocity >= ANOMALY_VELOCITY_THRESHOLD
        or event_type == "anomaly"
    )


def _send_kafka_sync(company_id: str, events: list[dict[str, Any]]) -> None:
    producer = KafkaProducer(
        bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
        key_serializer=lambda k: k.encode("utf-8"),
        value_serializer=lambda v: json.dumps(v).encode("utf-8"),
        request_timeout_ms=2500,
        api_version_auto_timeout_ms=2500,
    )
    try:
        for evt in events:
            producer.send(settings.KAFKA_EVENTS_TOPIC, key=company_id, value=evt)
        producer.flush(timeout=3)
    finally:
        producer.close()


def check_kafka_reachable() -> bool:
    try:
        producer = KafkaProducer(
            bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
            request_timeout_ms=1500,
            api_version_auto_timeout_ms=1500,
        )
        connected = bool(producer.bootstrap_connected())
        producer.close()
        return connected
    except Exception:
        return False


def normalize_outgoing_event(company_id: str, raw: dict[str, Any]) -> dict[str, Any]:
    flagged = is_anomalous_event(raw)
    return {
        "id": str(raw.get("event_id") or f"evt-{uuid.uuid4().hex[:10]}"),
        "timestamp": str(raw.get("timestamp") or datetime.now(UTC).isoformat()),
        "companyId": company_id,
        "eventType": str(raw.get("event_type") or "order"),
        "department": str(raw.get("department") or "General"),
        "amount": float(raw.get("amount") or 0.0),
        "status": "flagged" if flagged else "normal",
        "summary": str(raw.get("summary") or "Streaming business event received"),
        "isSimulated": bool(raw.get("is_simulated", False)),
    }


async def fanout_events_via_redis_and_db(
    company_id: UUID,
    raw_events: list[dict[str, Any]],
    db: AsyncSession,
) -> tuple[list[dict[str, Any]], int]:
    cid_str = str(company_id)
    formatted: list[dict[str, Any]] = []
    flagged_count = 0

    try:
        redis = get_redis()
    except RuntimeError:
        redis = None

    for raw in raw_events:
        payload = normalize_outgoing_event(cid_str, raw)
        formatted.append(payload)
        is_flagged = payload["status"] == "flagged"
        if is_flagged:
            flagged_count += 1
            db.add(
                Notification(
                    company_id=company_id,
                    severity=NotificationSeverity.CRITICAL,
                    category=NotificationCategory.ANOMALY,
                    title=f"Streaming anomaly in {payload['department']}",
                    message=payload["summary"],
                    is_read=False,
                    is_simulated=payload["isSimulated"],
                )
            )

        if redis is not None:
            serialized = json.dumps(payload)
            await redis.publish(f"ws:channel:company:{cid_str}", serialized)
            await redis.lpush(f"stream:events:company:{cid_str}", serialized)
            await redis.ltrim(f"stream:events:company:{cid_str}", 0, 99)
            kpi_key = f"stream:kpi:company:{cid_str}"
            await redis.hincrby(kpi_key, "total_events", 1)
            await redis.hincrbyfloat(kpi_key, "total_amount", payload["amount"])
            if is_flagged:
                await redis.hincrby(kpi_key, "anomaly_count", 1)

    await db.flush()
    return formatted, flagged_count


async def dispatch_stream_events(
    company_id: UUID,
    events: list[dict[str, Any]],
    db: AsyncSession,
) -> StreamDispatchResult:
    """Publish events to Kafka KRaft; fallback transparently to direct Redis/DB if broker offline."""
    cid_str = str(company_id)
    enriched = [{**evt, "company_id": cid_str} for evt in events]
    flagged_count = sum(1 for e in enriched if is_anomalous_event(e))

    try:
        await asyncio.to_thread(_send_kafka_sync, cid_str, enriched)
        formatted = [normalize_outgoing_event(cid_str, e) for e in enriched]
        return StreamDispatchResult(
            accepted_count=len(enriched),
            flagged_count=flagged_count,
            transport="kafka",
            events=formatted,
        )
    except Exception:
        formatted, flagged = await fanout_events_via_redis_and_db(company_id, enriched, db)
        return StreamDispatchResult(
            accepted_count=len(enriched),
            flagged_count=flagged,
            transport="redis_direct",
            events=formatted,
        )


def generate_simulated_burst(company_id: UUID, count: int = 8) -> list[dict[str, Any]]:
    cid_str = str(company_id)
    return [
        build_synthetic_event(cid_str, force_anomaly=(idx == count - 1))
        for idx in range(count)
    ]
