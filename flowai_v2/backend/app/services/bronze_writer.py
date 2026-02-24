from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

from app.core.config import get_settings

settings = get_settings()


class BronzeWriter:
    """Write structured/semi-structured records to bronze storage contract.

    Priority:
    1) Delta (deltalake) when available
    2) Parquet (pyarrow)
    3) JSONL fallback

    Media assets are preserved as-is and represented via manifest metadata.
    """

    def __init__(self):
        self.root = Path(settings.lakehouse_root).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _dataset_dir(self, tenant_id: str, dataset_name: str, domain_id: str = "default", data_product_id: str = "default") -> Path:
        safe = dataset_name.replace("/", "_").replace(" ", "_")
        d = self.root / tenant_id / domain_id / data_product_id / "bronze" / safe
        d.mkdir(parents=True, exist_ok=True)
        return d

    def write_rows(
        self,
        tenant_id: str,
        dataset_name: str,
        rows: list[dict[str, Any]],
        domain_id: str = "default",
        data_product_id: str = "default",
    ) -> dict[str, Any]:
        d = self._dataset_dir(tenant_id, dataset_name, domain_id=domain_id, data_product_id=data_product_id)
        ts = datetime.utcnow().strftime("%Y%m%d%H%M%S")

        # Delta first
        try:
            from deltalake import write_deltalake
            import pyarrow as pa  # type: ignore[import-untyped]

            table = pa.Table.from_pylist(rows)
            write_deltalake(str(d), table, mode="append")
            return {"path": str(d), "format": "delta", "rows": len(rows)}
        except Exception as delta_error:
            # Parquet second
            try:
                import pyarrow as pa  # type: ignore[import-untyped]
                import pyarrow.parquet as pq  # type: ignore[import-untyped]

                table = pa.Table.from_pylist(rows)
                out = d / f"part-{ts}.parquet"
                pq.write_table(table, out)
                return {
                    "path": str(out),
                    "format": "parquet",
                    "rows": len(rows),
                    "warning": f"delta unavailable: {delta_error}",
                }
            except Exception as pq_error:
                out = d / f"part-{ts}.jsonl"
                with out.open("w", encoding="utf-8") as f:
                    for r in rows:
                        f.write(json.dumps(r, default=str) + "\n")
                return {
                    "path": str(out),
                    "format": "jsonl",
                    "rows": len(rows),
                    "warning": f"delta+parquet unavailable: {delta_error}; {pq_error}",
                }

    def write_parquet_copy(
        self,
        tenant_id: str,
        dataset_name: str,
        source_parquet_path: str,
        expected_rows: int | None = None,
        domain_id: str = "default",
        data_product_id: str = "default",
    ) -> dict[str, Any]:
        d = self._dataset_dir(tenant_id, dataset_name, domain_id=domain_id, data_product_id=data_product_id)
        ts = datetime.utcnow().strftime("%Y%m%d%H%M%S")
        src = Path(source_parquet_path).expanduser().resolve()
        if not src.exists() or not src.is_file():
            raise FileNotFoundError(f"source parquet not found: {source_parquet_path}")
        out = d / f"part-{ts}.parquet"
        shutil.copy2(src, out)
        payload = {"path": str(out), "format": "parquet", "rows": int(expected_rows or 0), "copy_mode": "source_copy"}
        return payload

    def write_media_manifest(
        self,
        tenant_id: str,
        dataset_name: str,
        blob_refs: list[str],
        metadata: dict[str, Any],
        domain_id: str = "default",
        data_product_id: str = "default",
    ) -> dict[str, Any]:
        d = self._dataset_dir(tenant_id, dataset_name, domain_id=domain_id, data_product_id=data_product_id)
        ts = datetime.utcnow().strftime("%Y%m%d%H%M%S")
        out = d / f"media-manifest-{ts}.json"
        payload = {
            "blob_refs": blob_refs,
            "metadata": metadata,
            "written_at": datetime.utcnow().isoformat(),
        }
        out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return {"path": str(out), "format": "manifest", "items": len(blob_refs)}


def get_bronze_writer() -> BronzeWriter:
    return BronzeWriter()
