from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.core.governance import enforce_actor_scope
from app.models.api import APIResponse
from app.services.repository import get_repo

router = APIRouter(prefix="/api/v1/bronze", tags=["bronze"])
settings = get_settings()
repo = get_repo()


class BronzeSQLRequest(BaseModel):
    tenant_id: str = "default"
    domain_id: str = "default"
    data_product_id: str = "default"
    sql: str
    limit: int = Field(default=200, ge=1, le=5000)


def _tenant_bronze_dir(tenant_id: str, domain_id: str = "default", data_product_id: str = "default") -> Path:
    root = Path(settings.lakehouse_root).expanduser().resolve()
    scoped = root / tenant_id / domain_id / data_product_id / "bronze"
    legacy = root / tenant_id / "bronze"
    if scoped.exists() or not legacy.exists():
        return scoped
    return legacy


def _extract_manifest_blob_refs(ds_dir: Path) -> tuple[list[Path], list[Path]]:
    parquet_refs: list[Path] = []
    jsonl_refs: list[Path] = []
    for mf in sorted(ds_dir.glob("media-manifest-*.json")):
        try:
            payload = json.loads(mf.read_text(encoding="utf-8"))
        except Exception:
            continue
        refs: list[str] = []
        blob_refs = payload.get("blob_refs")
        if isinstance(blob_refs, list):
            refs.extend(str(r) for r in blob_refs if isinstance(r, str) and r)
        metadata = payload.get("metadata")
        if isinstance(metadata, dict):
            meta_path = metadata.get("path")
            if isinstance(meta_path, str) and meta_path:
                refs.append(meta_path)
        for ref in refs:
            p = Path(ref).expanduser()
            if not p.exists():
                continue
            suffix = p.suffix.lower()
            if suffix == ".parquet":
                parquet_refs.append(p.resolve())
            elif suffix == ".jsonl":
                jsonl_refs.append(p.resolve())
    # Preserve order while removing duplicates
    parquet_unique = list(dict.fromkeys(parquet_refs))
    jsonl_unique = list(dict.fromkeys(jsonl_refs))
    return parquet_unique, jsonl_unique


def _dataset_files(ds_dir: Path) -> tuple[list[Path], list[Path]]:
    parquet_files = sorted(ds_dir.glob("*.parquet"), key=lambda f: f.stat().st_mtime, reverse=True)
    jsonl_files = sorted(ds_dir.glob("*.jsonl"), key=lambda f: f.stat().st_mtime, reverse=True)
    if parquet_files or jsonl_files:
        return parquet_files, jsonl_files
    return _extract_manifest_blob_refs(ds_dir)


def _duckdb_quote(path_value: str) -> str:
    return "'" + path_value.replace("'", "''") + "'"


def _list_datasets_internal(tenant_id: str, domain_id: str, data_product_id: str) -> list[dict[str, Any]]:
    root = _tenant_bronze_dir(tenant_id, domain_id=domain_id, data_product_id=data_product_id)
    if not root.exists():
        return []

    items: list[dict[str, Any]] = []
    for p in sorted([d for d in root.iterdir() if d.is_dir()], key=lambda x: x.name):
        parquet_files, jsonl_files = _dataset_files(p)
        fmt = "parquet" if parquet_files else ("jsonl" if jsonl_files else "unknown")
        latest_file = None
        if parquet_files:
            latest_file = max(parquet_files, key=lambda f: f.stat().st_mtime)
        elif jsonl_files:
            latest_file = max(jsonl_files, key=lambda f: f.stat().st_mtime)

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


@router.get("/datasets", response_model=APIResponse)
def list_datasets(
    request: Request,
    tenant_id: str = "default",
    domain_id: str = "default",
    data_product_id: str = "default",
):
    enforce_actor_scope(
        request,
        tenant_id=tenant_id,
        domain_id=domain_id,
        data_product_id=data_product_id,
        action="bronze.list_datasets",
    )
    items = _list_datasets_internal(tenant_id=tenant_id, domain_id=domain_id, data_product_id=data_product_id)
    return APIResponse(success=True, message="ok", data={"items": items, "count": len(items)})


@router.get("/datasets/{dataset_name}/preview", response_model=APIResponse)
def preview_dataset(
    request: Request,
    dataset_name: str,
    tenant_id: str = "default",
    domain_id: str = "default",
    data_product_id: str = "default",
    limit: int = 20,
):
    enforce_actor_scope(
        request,
        tenant_id=tenant_id,
        domain_id=domain_id,
        data_product_id=data_product_id,
        action="bronze.preview_dataset",
    )
    root = _tenant_bronze_dir(tenant_id, domain_id=domain_id, data_product_id=data_product_id)
    ds_dir = root / dataset_name
    if not ds_dir.exists() or not ds_dir.is_dir():
        raise HTTPException(status_code=404, detail="dataset not found")

    parquet_files, jsonl_files = _dataset_files(ds_dir)

    try:
        if parquet_files:
            import pyarrow.dataset as ds  # type: ignore[import-untyped]

            source = str(ds_dir) if any(f.parent == ds_dir for f in parquet_files) else [str(f) for f in parquet_files]
            table = ds.dataset(source, format="parquet").head(max(1, min(200, limit)))
            parquet_rows = table.to_pylist()
            columns = list(table.column_names)
            return APIResponse(
                success=True,
                message="ok",
                data={"dataset": dataset_name, "columns": columns, "rows": parquet_rows, "count": len(parquet_rows)},
            )

        if jsonl_files:
            rows: list[dict[str, Any]] = []
            with jsonl_files[0].open("r", encoding="utf-8") as f:
                for i, line in enumerate(f):
                    if i >= limit:
                        break
                    line = line.strip()
                    if not line:
                        continue
                    rows.append(json.loads(line))
            columns = sorted({k for r in rows for k in r.keys()}) if rows else []
            return APIResponse(
                success=True,
                message="ok",
                data={"dataset": dataset_name, "columns": columns, "rows": rows, "count": len(rows)},
            )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    return APIResponse(success=True, message="ok", data={"dataset": dataset_name, "columns": [], "rows": [], "count": 0})


@router.delete("/datasets/{dataset_name}", response_model=APIResponse)
def delete_dataset(
    dataset_name: str,
    request: Request,
    tenant_id: str = "default",
    domain_id: str = "default",
    data_product_id: str = "default",
):
    enforce_actor_scope(
        request,
        tenant_id=tenant_id,
        domain_id=domain_id,
        data_product_id=data_product_id,
        action="bronze.delete_dataset",
    )
    root = _tenant_bronze_dir(tenant_id, domain_id=domain_id, data_product_id=data_product_id)
    ds_dir = root / dataset_name
    if not ds_dir.exists() or not ds_dir.is_dir():
        raise HTTPException(status_code=404, detail="dataset not found")
    shutil.rmtree(ds_dir)
    return APIResponse(
        success=True,
        message="dataset deleted",
        data={"tenant_id": tenant_id, "domain_id": domain_id, "data_product_id": data_product_id, "dataset": dataset_name},
    )


@router.delete("/datasets", response_model=APIResponse)
def delete_all_datasets(
    request: Request,
    tenant_id: str = "default",
    domain_id: str = "default",
    data_product_id: str = "default",
):
    enforce_actor_scope(
        request,
        tenant_id=tenant_id,
        domain_id=domain_id,
        data_product_id=data_product_id,
        action="bronze.delete_all_datasets",
    )
    root = _tenant_bronze_dir(tenant_id, domain_id=domain_id, data_product_id=data_product_id)
    if not root.exists():
        return APIResponse(
            success=True,
            message="ok",
            data={"tenant_id": tenant_id, "domain_id": domain_id, "data_product_id": data_product_id, "deleted": 0},
        )

    deleted = 0
    for p in root.iterdir():
        if p.is_dir():
            shutil.rmtree(p)
            deleted += 1
    return APIResponse(
        success=True,
        message="datasets deleted",
        data={"tenant_id": tenant_id, "domain_id": domain_id, "data_product_id": data_product_id, "deleted": deleted},
    )


@router.post("/sql/query", response_model=APIResponse)
def query_bronze_sql(req: BronzeSQLRequest, request: Request):
    enforce_actor_scope(
        request,
        tenant_id=req.tenant_id,
        domain_id=req.domain_id,
        data_product_id=req.data_product_id,
        action="bronze.sql_query",
    )
    sql = (req.sql or "").strip()
    if not sql:
        raise HTTPException(status_code=400, detail="sql is required")
    if re.search(r"\b(insert|update|delete|drop|alter|create|truncate|attach|copy)\b", sql, re.IGNORECASE):
        raise HTTPException(status_code=400, detail="only read-only SQL is allowed")

    root = _tenant_bronze_dir(req.tenant_id, domain_id=req.domain_id, data_product_id=req.data_product_id)
    if not root.exists():
        return APIResponse(success=True, message="ok", data={"columns": [], "rows": [], "count": 0})

    try:
        import duckdb

        con = duckdb.connect(database=":memory:")
        views_registered = []
        for ds_dir in sorted([d for d in root.iterdir() if d.is_dir()], key=lambda x: x.name):
            parquet_files, _ = _dataset_files(ds_dir)
            if not parquet_files:
                continue
            # Register two aliases:
            # 1) canonical snake-case alias (easy to type)
            # 2) exact dataset name (quoted), so users can query by dataset label as-is
            view_name = re.sub(r"[^a-zA-Z0-9_]", "_", ds_dir.name).lower()
            exact_view_name = ds_dir.name.replace('"', '""')
            if any(f.parent == ds_dir for f in parquet_files):
                parquet_ref = _duckdb_quote(str((ds_dir / "*.parquet").resolve()))
            else:
                parquet_ref = "[" + ",".join(_duckdb_quote(str(p)) for p in parquet_files) + "]"
            con.execute(f"CREATE VIEW {view_name} AS SELECT * FROM read_parquet({parquet_ref})")
            con.execute(f'CREATE VIEW "{exact_view_name}" AS SELECT * FROM read_parquet({parquet_ref})')
            views_registered.append(view_name)
            views_registered.append(ds_dir.name)

        query = sql.rstrip().rstrip(";")
        if " limit " not in query.lower():
            query = f"{query} LIMIT {int(req.limit)}"
        result = con.execute(query)
        rows_raw = result.fetchall()
        columns = [c[0] for c in (result.description or [])]
        rows = [dict(zip(columns, row)) for row in rows_raw]
        return APIResponse(
            success=True,
            message="ok",
            data={
                "columns": columns,
                "rows": rows,
                "count": len(rows),
                "views": views_registered,
            },
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"sql query failed: {e}")


@router.get("/metadata", response_model=APIResponse)
def list_bronze_metadata(
    request: Request,
    tenant_id: str = "default",
    domain_id: str = "default",
    data_product_id: str = "default",
    source_name: str | None = None,
):
    enforce_actor_scope(
        request,
        tenant_id=tenant_id,
        domain_id=domain_id,
        data_product_id=data_product_id,
        action="bronze.list_metadata",
    )
    datasets = _list_datasets_internal(tenant_id=tenant_id, domain_id=domain_id, data_product_id=data_product_id)
    source_filter = str(source_name or "").strip().lower()
    if source_filter:
        datasets = [
            d
            for d in datasets
            if str(str(d.get("dataset") or "").split("__", 1)[0]).strip().lower() == source_filter
        ]
    items: list[dict[str, Any]] = []
    for d in datasets:
        dataset = str(d.get("dataset") or "").strip()
        if not dataset:
            continue
        profile = repo.get_latest_metadata_profile(
            tenant_id=tenant_id,
            domain_id=domain_id,
            data_product_id=data_product_id,
            dataset_name=dataset,
        )
        glossary_count = 0
        if profile:
            entries = repo.get_glossary_entries_for_run(
                tenant_id=tenant_id,
                domain_id=domain_id,
                data_product_id=data_product_id,
                run_id=str(profile.get("run_id")),
                dataset_name=dataset,
            )
            glossary_count = len(entries)
        items.append(
            {
                "dataset": dataset,
                "source_name": dataset.split("__", 1)[0] if "__" in dataset else dataset,
                "format": d.get("format"),
                "files": d.get("files"),
                "asset_class": (profile or {}).get("asset_class"),
                "inferred_keys": (profile or {}).get("inferred_keys", []),
                "inferred_timestamps": (profile or {}).get("inferred_timestamps", []),
                "pii_flags": (profile or {}).get("pii_flags", []),
                "tags": (profile or {}).get("tags", []),
                "summary": (profile or {}).get("summary"),
                "glossary_entries": glossary_count,
                "run_id": (profile or {}).get("run_id"),
            }
        )
    return APIResponse(success=True, message="ok", data={"items": items, "count": len(items)})


@router.delete("/metadata/cache", response_model=APIResponse)
def clear_bronze_metadata_cache(
    request: Request,
    tenant_id: str = "default",
    domain_id: str = "default",
    data_product_id: str = "default",
    dataset_name: str | None = None,
):
    enforce_actor_scope(
        request,
        tenant_id=tenant_id,
        domain_id=domain_id,
        data_product_id=data_product_id,
        action="bronze.clear_metadata_cache",
    )
    deleted = repo.clear_metadata_cache(
        tenant_id=tenant_id,
        domain_id=domain_id,
        data_product_id=data_product_id,
        dataset_name=dataset_name,
    )
    return APIResponse(
        success=True,
        message="metadata cache cleared",
        data={
            "tenant_id": tenant_id,
            "domain_id": domain_id,
            "data_product_id": data_product_id,
            "dataset_name": dataset_name,
            **deleted,
        },
    )


@router.get("/glossary", response_model=APIResponse)
def list_bronze_glossary(
    request: Request,
    tenant_id: str = "default",
    domain_id: str = "default",
    data_product_id: str = "default",
    dataset_name: str | None = None,
    source_name: str | None = None,
):
    enforce_actor_scope(
        request,
        tenant_id=tenant_id,
        domain_id=domain_id,
        data_product_id=data_product_id,
        action="bronze.list_glossary",
    )

    datasets = _list_datasets_internal(tenant_id=tenant_id, domain_id=domain_id, data_product_id=data_product_id)
    dataset_filter = str(dataset_name or "").strip()
    source_filter = str(source_name or "").strip().lower()
    if dataset_filter:
        datasets = [d for d in datasets if str(d.get("dataset")) == dataset_filter]
    if source_filter:
        datasets = [
            d
            for d in datasets
            if str(str(d.get("dataset") or "").split("__", 1)[0]).strip().lower() == source_filter
        ]

    items: list[dict[str, Any]] = []
    for d in datasets:
        dataset = str(d.get("dataset") or "").strip()
        if not dataset:
            continue
        profile = repo.get_latest_metadata_profile(
            tenant_id=tenant_id,
            domain_id=domain_id,
            data_product_id=data_product_id,
            dataset_name=dataset,
        )
        if not profile:
            continue
        run_id = str(profile.get("run_id") or "").strip()
        if not run_id:
            continue
        entries = repo.get_glossary_entries_for_run(
            tenant_id=tenant_id,
            domain_id=domain_id,
            data_product_id=data_product_id,
            run_id=run_id,
            dataset_name=dataset,
        )
        for entry in entries:
            items.append(
                {
                    "dataset": dataset,
                    "source_name": dataset.split("__", 1)[0] if "__" in dataset else dataset,
                    "run_id": run_id,
                    "term": str(entry.get("term") or ""),
                    "definition": str(entry.get("definition") or ""),
                    "column_name": str(entry.get("column_name") or ""),
                }
            )
    return APIResponse(success=True, message="ok", data={"items": items, "count": len(items)})
