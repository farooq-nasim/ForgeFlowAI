from __future__ import annotations

from app.connectors.base import Connector, ExtractedObject


class StreamConnector(Connector):
    def can_handle(self, source_type: str) -> bool:
        return source_type == "stream"

    def extract(self, config: dict, objects: list[str] | None = None) -> list[ExtractedObject]:
        # Placeholder for Kafka/Kinesis/PubSub adapters.
        # For now this returns no events and keeps contract stable.
        return []
