from __future__ import annotations

import json
import os
import random
import uuid
from datetime import UTC, datetime
from typing import Any

from kafka import KafkaProducer

DEPARTMENTS = ("Sales", "Marketing", "Operations", "Risk")


def build_synthetic_event(company_id: str, force_anomaly: bool = False) -> dict[str, Any]:
    """Build a clearly tagged synthetic business event for streaming demos and testing."""
    is_anomaly = force_anomaly or random.random() < 0.2
    department = "Risk" if is_anomaly else random.choice(DEPARTMENTS)
    amount = (
        round(random.uniform(12000.0, 35000.0), 2)
        if is_anomaly
        else round(random.uniform(45.0, 2400.0), 2)
    )
    velocity = random.randint(8, 18) if is_anomaly else random.randint(1, 3)
    event_type = "anomaly" if is_anomaly else random.choice(("order", "payment", "sensor"))

    return {
        "event_id": f"evt-{uuid.uuid4().hex[:10]}",
        "company_id": company_id,
        "event_type": event_type,
        "department": department,
        "amount": amount,
        "velocity_1h": velocity,
        "timestamp": datetime.now(UTC).isoformat(),
        "summary": (
            f"Anomalous velocity/amount spike detected (${amount:,.2f}, velocity={velocity}/hr)"
            if is_anomaly
            else f"Processed {event_type} event in {department} (${amount:,.2f})"
        ),
        "is_simulated": True,
    }


def publish_synthetic_events(
    company_id: str,
    count: int = 10,
    bootstrap_servers: str | None = None,
    topic: str | None = None,
) -> list[dict[str, Any]]:
    servers = bootstrap_servers or os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
    target_topic = topic or os.getenv("KAFKA_EVENTS_TOPIC", "tenant.events")

    producer = KafkaProducer(
        bootstrap_servers=servers,
        key_serializer=lambda k: k.encode("utf-8"),
        value_serializer=lambda v: json.dumps(v).encode("utf-8"),
        request_timeout_ms=5000,
    )
    events: list[dict[str, Any]] = []
    try:
        for i in range(count):
            event = build_synthetic_event(company_id, force_anomaly=(i == count - 1))
            producer.send(target_topic, key=company_id, value=event)
            events.append(event)
        producer.flush(timeout=5)
    finally:
        producer.close()
    return events
