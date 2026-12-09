from __future__ import annotations

import os

from kafka.admin import KafkaAdminClient, NewTopic
from kafka.errors import TopicAlreadyExistsError

DEFAULT_TOPICS = (
    ("tenant.events", 3),
    ("tenant.anomalies", 3),
)


def ensure_kafka_topics(bootstrap_servers: str | None = None) -> list[str]:
    servers = bootstrap_servers or os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
    admin = KafkaAdminClient(bootstrap_servers=servers, request_timeout_ms=5000)
    created: list[str] = []
    try:
        existing = set(admin.list_topics())
        to_create = [
            NewTopic(name=name, num_partitions=parts, replication_factor=1)
            for name, parts in DEFAULT_TOPICS
            if name not in existing
        ]
        if to_create:
            try:
                admin.create_topics(new_topics=to_create, validate_only=False)
                created = [t.name for t in to_create]
            except TopicAlreadyExistsError:
                pass
        return created
    finally:
        admin.close()


if __name__ == "__main__":
    result = ensure_kafka_topics()
    print(f"Kafka topics ensured. Newly created: {result}")
