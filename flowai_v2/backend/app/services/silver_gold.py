from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

from app.core.config import get_settings

settings = get_settings()


class SilverGoldService:
    def __init__(self) -> None:
        self.root = Path(settings.lakehouse_root).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _layer_root(self, tenant_id: str, domain_id: str, data_product_id: str, layer: str) -> Path:
        d = self.root / tenant_id / domain_id / data_product_id / layer
        d.mkdir(parents=True, exist_ok=True)
        return d

    def _dataset_dir(self, tenant_id: str, domain_id: str, data_product_id: str, layer: str, dataset_name: str) -> Path:
        safe = dataset_name.replace("/", "_").replace(" ", "_")
        d = self._layer_root(tenant_id, domain_id, data_product_id, layer) / safe
        d.mkdir(parents=True, exist_ok=True)
        return d

    def _dataset_path(self, tenant_id: str, domain_id: str, data_product_id: str, layer: str, dataset_name: str) -> Path:
        safe = dataset_name.replace("/", "_").replace(" ", "_")
        return self.root / tenant_id / domain_id / data_product_id / layer / safe

    def _read_dataset(self, dataset_dir: Path) -> tuple[list[str], list[dict[str, Any]]]:
        parquet_files = sorted(dataset_dir.glob("*.parquet"), key=lambda p: p.stat().st_mtime, reverse=True)
        jsonl_files = sorted(dataset_dir.glob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)

        if parquet_files:
            import pyarrow.dataset as ds  # type: ignore[import-untyped]

            table = ds.dataset(str(dataset_dir), format="parquet").to_table()
            return list(table.column_names), table.to_pylist()

        rows: list[dict[str, Any]] = []
        if jsonl_files:
            with jsonl_files[0].open("r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        obj = json.loads(line)
                        if isinstance(obj, dict):
                            rows.append(obj)
                    except Exception:
                        continue
            columns = sorted({k for r in rows for k in r.keys()}) if rows else []
            return columns, rows

        return [], []

    def list_layer_datasets(self, tenant_id: str, domain_id: str, data_product_id: str, layer: str) -> list[dict[str, Any]]:
        root = self._layer_root(tenant_id, domain_id, data_product_id, layer)
        items: list[dict[str, Any]] = []
        for p in sorted([d for d in root.iterdir() if d.is_dir()], key=lambda x: x.name):
            parquet_files = sorted(p.glob("*.parquet"), key=lambda f: f.stat().st_mtime, reverse=True)
            jsonl_files = sorted(p.glob("*.jsonl"), key=lambda f: f.stat().st_mtime, reverse=True)
            fmt = "parquet" if parquet_files else ("jsonl" if jsonl_files else "unknown")
            latest_file = parquet_files[0] if parquet_files else (jsonl_files[0] if jsonl_files else None)
            items.append(
                {
                    "dataset": p.name,
                    "path": str(p),
                    "format": fmt,
                    "files": len(parquet_files) + len(jsonl_files),
                    "latest_file": str(latest_file) if latest_file else None,
                }
            )
        return items

    def materialize_silver(
        self,
        *,
        tenant_id: str,
        domain_id: str,
        data_product_id: str,
        bronze_dataset: str,
        silver_dataset: str,
        mode: str = "overwrite",
    ) -> dict[str, Any]:
        bronze_scoped = self._dataset_path(tenant_id, domain_id, data_product_id, "bronze", bronze_dataset)
        bronze_legacy = self.root / tenant_id / "bronze" / bronze_dataset
        source_dir = bronze_scoped if bronze_scoped.exists() or not bronze_legacy.exists() else bronze_legacy
        if not source_dir.exists() or not source_dir.is_dir():
            raise FileNotFoundError(f"bronze dataset not found: {bronze_dataset}")

        columns, rows = self._read_dataset(source_dir)
        if not rows:
            return {
                "source_dataset": bronze_dataset,
                "target_dataset": silver_dataset,
                "rows": 0,
                "columns": [],
                "path": str(self._dataset_path(tenant_id, domain_id, data_product_id, "silver", silver_dataset)),
                "mode": mode,
            }

        normalized_rows: list[dict[str, Any]] = []
        for row in rows:
            normalized_row: dict[str, Any] = {}
            for k, v in row.items():
                nk = str(k).strip().lower().replace(" ", "_")
                normalized_row[nk] = v.strip() if isinstance(v, str) else v
            normalized_rows.append(normalized_row)

        target_dir = self._dataset_dir(tenant_id, domain_id, data_product_id, "silver", silver_dataset)
        if mode == "overwrite" and target_dir.exists():
            shutil.rmtree(target_dir)
            target_dir.mkdir(parents=True, exist_ok=True)

        ts = datetime.utcnow().strftime("%Y%m%d%H%M%S")
        out_path = target_dir / f"part-{ts}.parquet"

        import pyarrow as pa  # type: ignore[import-untyped]
        import pyarrow.parquet as pq  # type: ignore[import-untyped]

        table = pa.Table.from_pylist(normalized_rows)
        pq.write_table(table, out_path)

        return {
            "source_dataset": bronze_dataset,
            "target_dataset": silver_dataset,
            "rows": len(normalized_rows),
            "columns": list(table.column_names),
            "path": str(out_path),
            "mode": mode,
        }

    def materialize_gold(
        self,
        *,
        tenant_id: str,
        domain_id: str,
        data_product_id: str,
        silver_dataset: str,
        gold_dataset: str,
        mode: str = "overwrite",
        selected_columns: list[str] | None = None,
    ) -> dict[str, Any]:
        source_dir = self._dataset_path(tenant_id, domain_id, data_product_id, "silver", silver_dataset)
        if not source_dir.exists() or not source_dir.is_dir():
            raise FileNotFoundError(f"silver dataset not found: {silver_dataset}")

        columns, rows = self._read_dataset(source_dir)
        if selected_columns:
            selected = [c for c in selected_columns if c in columns]
        else:
            selected = columns

        projected = [{k: row.get(k) for k in selected} for row in rows]

        target_dir = self._dataset_dir(tenant_id, domain_id, data_product_id, "gold", gold_dataset)
        if mode == "overwrite" and target_dir.exists():
            shutil.rmtree(target_dir)
            target_dir.mkdir(parents=True, exist_ok=True)

        ts = datetime.utcnow().strftime("%Y%m%d%H%M%S")
        out_path = target_dir / f"part-{ts}.parquet"

        import pyarrow as pa  # type: ignore[import-untyped]
        import pyarrow.parquet as pq  # type: ignore[import-untyped]

        table = pa.Table.from_pylist(projected)
        pq.write_table(table, out_path)

        return {
            "source_dataset": silver_dataset,
            "target_dataset": gold_dataset,
            "rows": len(projected),
            "columns": list(table.column_names),
            "path": str(out_path),
            "mode": mode,
        }


_silver_gold: SilverGoldService | None = None


def get_silver_gold_service() -> SilverGoldService:
    global _silver_gold
    if _silver_gold is None:
        _silver_gold = SilverGoldService()
    return _silver_gold
