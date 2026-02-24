from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from app.connectors.base import Connector, ExtractedObject


MEDIA_EXT = {".mp4", ".mov", ".avi", ".mkv", ".mp3", ".wav", ".m4a", ".flac", ".png", ".jpg", ".jpeg"}
DEFAULT_PARQUET_PROFILE_SAMPLE_ROWS = 5000


class FileConnector(Connector):
    def can_handle(self, source_type: str) -> bool:
        return source_type == "file"

    def extract(self, config: dict[str, Any], objects: list[str] | None = None) -> list[ExtractedObject]:
        base = Path(config.get("base_path", ".")).expanduser().resolve()
        paths = [base / p for p in objects] if objects else [p for p in base.iterdir() if p.is_file()]

        result: list[ExtractedObject] = []
        for p in paths:
            ext = p.suffix.lower()
            if ext in {".parquet"}:
                import pyarrow.parquet as pq  # type: ignore[import-untyped]
                import pyarrow as pa  # type: ignore[import-untyped]

                sample_limit = int(config.get("parquet_profile_sample_rows", DEFAULT_PARQUET_PROFILE_SAMPLE_ROWS) or DEFAULT_PARQUET_PROFILE_SAMPLE_ROWS)
                sample_limit = max(100, min(sample_limit, 50000))

                pf = pq.ParquetFile(str(p))
                schema = {field.name: str(field.type) for field in pf.schema_arrow}
                total_rows = int(pf.metadata.num_rows) if pf.metadata is not None else 0

                sampled_rows: list[dict[str, Any]] = []
                if total_rows > 0:
                    batches: list[pa.RecordBatch] = []
                    taken = 0
                    for batch in pf.iter_batches(batch_size=2048):
                        batches.append(batch)
                        taken += batch.num_rows
                        if taken >= sample_limit:
                            break
                    if batches:
                        sampled_rows = pa.Table.from_batches(batches).slice(0, sample_limit).to_pylist()

                result.append(
                    ExtractedObject(
                        name=p.name,
                        kind="table",
                        schema=schema,
                        rows=sampled_rows,
                        blob_refs=[],
                        metadata={
                            "source": "file",
                            "path": str(p),
                            "format": "parquet",
                            "rows": total_rows,
                            "sample_rows": len(sampled_rows),
                            "sampled_for_profile": bool(total_rows > len(sampled_rows)),
                            "bronze_copy_strategy": "source_parquet_copy",
                        },
                        preview=sampled_rows[:5],
                    )
                )
                continue

            if ext in {".csv"}:
                with p.open("r", encoding="utf-8", newline="") as f:
                    reader = csv.DictReader(f)
                    csv_rows = list(reader)
                    schema = {k: "string" for k in (reader.fieldnames or [])}
                result.append(
                    ExtractedObject(
                        name=p.name,
                        kind="table",
                        schema=schema,
                        rows=csv_rows,
                        blob_refs=[],
                        metadata={"source": "file", "path": str(p), "format": "csv"},
                        preview=csv_rows[:5],
                    )
                )
                continue

            if ext in {".json", ".jsonl", ".ndjson"}:
                text = p.read_text(encoding="utf-8")
                json_rows: list[dict[str, Any]] = []
                if ext == ".json":
                    data = json.loads(text)
                    if isinstance(data, list):
                        json_rows = [x for x in data if isinstance(x, dict)]
                    elif isinstance(data, dict):
                        json_rows = [data]
                else:
                    for line in text.splitlines():
                        line = line.strip()
                        if not line:
                            continue
                        obj = json.loads(line)
                        if isinstance(obj, dict):
                            json_rows.append(obj)
                schema = {k: type(v).__name__ for r in json_rows[:50] for k, v in r.items()}
                result.append(
                    ExtractedObject(
                        name=p.name,
                        kind="json",
                        schema=schema,
                        rows=json_rows,
                        blob_refs=[],
                        metadata={"source": "file", "path": str(p), "format": ext.lstrip(".")},
                        preview=json_rows[:5],
                    )
                )
                continue

            if ext in MEDIA_EXT:
                kind = "audio" if ext in {".mp3", ".wav", ".m4a", ".flac"} else "video" if ext in {".mp4", ".mov", ".avi", ".mkv"} else "image"
                result.append(
                    ExtractedObject(
                        name=p.name,
                        kind=kind,
                        schema={},
                        rows=[],
                        blob_refs=[str(p)],
                        metadata={"source": "file", "path": str(p), "format": ext.lstrip("."), "size_bytes": p.stat().st_size},
                        preview=[],
                    )
                )
                continue

            # Unsupported file type preserved as blob metadata-only
            result.append(
                ExtractedObject(
                    name=p.name,
                    kind="document",
                    schema={},
                    rows=[],
                    blob_refs=[str(p)],
                    metadata={"source": "file", "path": str(p), "format": ext.lstrip("."), "size_bytes": p.stat().st_size},
                    preview=[],
                )
            )

        return result
