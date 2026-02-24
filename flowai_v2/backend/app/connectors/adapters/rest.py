from __future__ import annotations

from typing import Any

import httpx

from app.connectors.base import Connector, ExtractedObject


class RestConnector(Connector):
    def can_handle(self, source_type: str) -> bool:
        return source_type == "rest"

    def extract(self, config: dict[str, Any], objects: list[str] | None = None) -> list[ExtractedObject]:
        base_url = config.get("base_url")
        if not base_url:
            raise ValueError("rest connector requires config.base_url")
        endpoints = objects or config.get("endpoints", [])
        headers = config.get("headers", {})
        if not endpoints:
            raise ValueError("No REST endpoints provided")

        out: list[ExtractedObject] = []
        with httpx.Client(timeout=60.0, headers=headers) as client:
            for ep in endpoints:
                resp = client.get(f"{base_url.rstrip('/')}/{ep.lstrip('/')}")
                resp.raise_for_status()
                data = resp.json()
                rows: list[dict[str, Any]] = []
                if isinstance(data, list):
                    rows = [x for x in data if isinstance(x, dict)]
                elif isinstance(data, dict):
                    rows = [data]
                schema = {k: type(v).__name__ for r in rows[:50] for k, v in r.items()}
                out.append(
                    ExtractedObject(
                        name=ep.replace("/", "_") or "root",
                        kind="json",
                        schema=schema,
                        rows=rows,
                        blob_refs=[],
                        metadata={"source": "rest", "endpoint": ep, "status_code": resp.status_code},
                        preview=rows[:5],
                    )
                )
        return out
