from __future__ import annotations

from app.connectors.base import Connector


class ConnectorRegistry:
    def __init__(self):
        self._connectors: list[Connector] = []

    def register(self, connector: Connector) -> None:
        self._connectors.append(connector)

    def resolve(self, source_type: str) -> Connector:
        for connector in self._connectors:
            if connector.can_handle(source_type):
                return connector
        raise ValueError(f"No connector registered for source_type={source_type}")


_registry: ConnectorRegistry | None = None


def get_registry() -> ConnectorRegistry:
    global _registry
    if _registry is None:
        _registry = ConnectorRegistry()
    return _registry
