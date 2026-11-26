"""SYS-T13: the Kafka client must be created on first publish, not at import."""

import uuid
from unittest.mock import MagicMock, patch

from shared.events.producer import KafkaProducer
from shared.events.schemas import BaseEvent
from shared.events.topics import KafkaTopic


def test_construction_does_not_connect():
    with patch("shared.events.producer._KafkaProducer") as client_cls:
        KafkaProducer()
        client_cls.assert_not_called()


def test_first_publish_creates_client_once_and_sends():
    with patch("shared.events.producer._KafkaProducer") as client_cls:
        client = MagicMock()
        client_cls.return_value = client
        producer = KafkaProducer()
        event = BaseEvent(tenant_id="tenant-a", event_id=uuid.uuid4())

        producer.publish(KafkaTopic.INGESTION_RAW, event)
        producer.publish(KafkaTopic.INGESTION_RAW, event)

        client_cls.assert_called_once()
        assert client.send.call_count == 2
        topic, = client.send.call_args.args
        assert topic == str(KafkaTopic.INGESTION_RAW)
        assert client.send.call_args.kwargs["value"]["tenant_id"] == "tenant-a"


def test_close_without_publish_is_a_no_op():
    with patch("shared.events.producer._KafkaProducer") as client_cls:
        KafkaProducer().close()
        client_cls.assert_not_called()
