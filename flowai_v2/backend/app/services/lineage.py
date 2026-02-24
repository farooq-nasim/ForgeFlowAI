from __future__ import annotations

from typing import Any


def build_lineage_record(source_name: str, object_name: str, bronze_path: str, fmt: str) -> dict[str, Any]:
    return {
        "source": source_name,
        "object": object_name,
        "target_layer": "bronze",
        "target_path": bronze_path,
        "format": fmt,
    }
