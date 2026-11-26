"""Compose creates every Kafka topic the code uses before services subscribe (F17 finding 2026-11-21:
a consumer on a not-yet-existing, auto-created topic spun at 100% CPU in kafka-python)."""

import re
from pathlib import Path

from shared.events.topics import KafkaTopic

ROOT = Path(__file__).resolve().parents[2]


def test_kafka_init_creates_exactly_the_code_topics():
    compose = (ROOT / "docker-compose.infra.yml").read_text(encoding="utf-8")
    block = compose[compose.index("  kafka-init:"):compose.index('echo "Kafka topics created."')]
    created = set()
    for loop in re.findall(r"for t in ([^;]+);", block):
        created |= set(loop.split())
    assert created == {str(t) for t in KafkaTopic}
