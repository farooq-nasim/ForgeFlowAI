from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class ExtractedObject(dict):
    """Canonical extraction payload.

    keys:
      name: logical object name
      kind: table|json|event|video|audio|voice|image|document
      schema: dict
      rows: list[dict]   # structured/semi-structured
      blob_refs: list[str]  # media paths/urls
      metadata: dict
      preview: list[dict]
    """


class Connector(ABC):
    @abstractmethod
    def can_handle(self, source_type: str) -> bool:
        raise NotImplementedError

    @abstractmethod
    def extract(self, config: dict[str, Any], objects: list[str] | None = None) -> list[ExtractedObject]:
        raise NotImplementedError
