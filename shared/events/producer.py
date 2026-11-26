import json
import os

from kafka import KafkaProducer as _KafkaProducer
from pydantic import BaseModel

from .topics import KafkaTopic


class KafkaProducer:
    """Thin wrapper around kafka-python producer for publishing Pydantic events.

    The underlying client is created on first publish(), not at construction:
    kafka-python 3.x connects in its constructor, so creating it at import time
    made every module importing shared.events fail when Kafka was unreachable
    (tests, and service start-up during a Kafka outage). Fixed 2026-11-15, SYS-T13.
    """

    def __init__(self) -> None:
        self._producer: _KafkaProducer | None = None

    def _client(self) -> _KafkaProducer:
        if self._producer is None:
            self._producer = _KafkaProducer(
                bootstrap_servers=os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092"),
                value_serializer=lambda v: json.dumps(v).encode("utf-8"),
                key_serializer=lambda k: k.encode("utf-8") if k else None,
                acks="all",
                retries=3,
            )
        return self._producer

    def publish(self, topic: KafkaTopic, event: BaseModel, key: str | None = None) -> None:
        payload = json.loads(event.model_dump_json())
        client = self._client()
        client.send(str(topic), value=payload, key=key)
        client.flush()

    def close(self) -> None:
        if self._producer is not None:
            self._producer.close()
            self._producer = None


# Module-level singleton — the Kafka client inside it is created on first publish().
kafka_producer = KafkaProducer()
