"""Ingest routes — direct Python ingest (no LLM agent), streamed via SSE."""
import asyncio
import json
import re
import shutil
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import pandas as pd
import pyarrow as pa
from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.config import get_settings
from app.services.database import get_db_service
from app.services.file_ingest_service import ALL_SUPPORTED, detect_format, get_file_service  # noqa: F401
from app.services.iceberg import get_iceberg_service
from app.services.source_semantics import bronze_table_name, canonical_source_type

router          = APIRouter(prefix="/api/v1/ingest", tags=["ingest"])
db_service      = get_db_service()
iceberg_service = get_iceberg_service()
file_service    = get_file_service()
settings        = get_settings()

UPLOAD_DIR = Path(tempfile.gettempdir()) / "meridianflowai_uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

_FILE_SOURCE_TYPES = {"csv", "tsv", "parquet", "pq", "json", "jsonl", "ndjson",
                      "avro", "excel", "text", "image"}

# Persistent file source dir — same as sources.py uses
FILE_SOURCES_DIR = Path.home() / ".meridianflowai" / "file_sources"
FILE_SOURCES_DIR.mkdir(parents=True, exist_ok=True)


def _clean_col(name: str) -> str:
    name = re.sub(r"[^\w]", "_", str(name)).lower().strip("_")
    if name and name[0].isdigit():
        name = "col_" + name
    return name or "col"


def _quality_profile_for_source(source_type: str) -> str:
    profile = db_service.get_quality_profile_for_source(canonical_source_type(source_type))
    if profile and profile.get("profile_id"):
        return str(profile["profile_id"])
    return "file_tabular_v1"


def _record_hashes_from_arrow(table: pa.Table) -> pa.Array:
    """Stable row hashes for dedupe/lineage across source types."""
    if table.num_rows == 0:
        return pa.array([], type=pa.string())
    df = table.to_pandas()
    row_hashes = pd.util.hash_pandas_object(df.astype("string"), index=False).astype(str)
    return pa.array(row_hashes.tolist(), type=pa.string())


def _sample_values(series: pd.Series, limit: int = 3) -> list[str]:
    out: list[str] = []
    for v in series.dropna().head(limit).tolist():
        out.append(str(v))
    return out


def _persist_metadata_and_glossary(
    *,
    target_table: str,
    source_name: str,
    col_names: list[str],
    col_types: list[str],
    sample_map: dict[str, list[str]],
    with_metadata: bool = True,
    with_glossary: bool = True,
) -> int:
    """Save lightweight metadata/glossary entries and return glossary count."""
    glossary_count = 0
    for col, dtype in zip(col_names, col_types):
        if col.startswith("_"):
            continue
        if with_metadata:
            try:
                db_service.save_metadata_entry({
                    "table_name": target_table,
                    "source_database": source_name,
                    "column_name": col,
                    "data_type": dtype,
                    "description": f"Column {col} from {target_table}",
                    "is_primary_key": False,
                    "is_nullable": True,
                    "sample_values": sample_map.get(col, []),
                })
            except Exception:
                # Metadata is best-effort and should never fail ingest.
                pass
        if with_glossary:
            try:
                db_service.save_glossary_entry({
                    "term": col,
                    "definition": f"Field '{col}' in table '{target_table}'.",
                    "source_table": target_table,
                    "source_column": col,
                    "data_type": dtype,
                    "examples": sample_map.get(col, []),
                    "related_terms": [],
                })
                glossary_count += 1
            except Exception:
                # Glossary is best-effort and should never fail ingest.
                pass
    return glossary_count


def _emit(event: str, msg: str, pct: int, **extra) -> str:
    return f"data: {json.dumps({'event': event, 'msg': msg, 'pct': pct, **extra})}\n\n"


# ── Request models ──────────────────────────────────────────────────────────────

class DBIngestRequest(BaseModel):
    source_id:        str
    source_name:      Optional[str] = None
    tables:           Optional[list[str]] = None
    target_namespace: str = "bronze"
    target_schema:    str = "bronze"
    incremental:      bool = False
    with_metadata:    bool = True
    with_glossary:    bool = True
    model:            Optional[str] = None


class FileIngestRequest(BaseModel):
    session_id:       str
    files:            Optional[list[str]] = None
    source_name:      str = "file_upload"
    target_namespace: str = "bronze"
    target_schema:    str = "bronze"
    extract_with_llm: bool = False
    model:            Optional[str] = None


# ── Upload staging ──────────────────────────────────────────────────────────────

@router.post("/upload")
async def upload_files(files: list[UploadFile] = File(...)):
    session_id  = str(uuid.uuid4())[:8]
    session_dir = UPLOAD_DIR / session_id
    session_dir.mkdir(parents=True, exist_ok=True)

    saved, errors = [], []
    for upload in files:
        fname = upload.filename or f"file_{len(saved)}.bin"
        ext   = Path(fname).suffix.lower()
        if ext not in ALL_SUPPORTED:
            errors.append(f"{fname}: unsupported type {ext}")
            continue
        dest = session_dir / fname
        with open(str(dest), "wb") as f:
            shutil.copyfileobj(upload.file, f)
        saved.append({"name": fname, "size": dest.stat().st_size, "format": detect_format(fname)})

    if not saved:
        shutil.rmtree(session_dir, ignore_errors=True)
        raise HTTPException(400, f"No supported files uploaded. Errors: {errors}")

    return {"session_id": session_id, "upload_dir": str(session_dir),
            "files": saved, "total": len(saved), "errors": errors}


# ── Direct DB ingest (no LLM) ───────────────────────────────────────────────────

async def _stream_db_ingest(
    source_id: str,
    source_name: str,
    source_type: str,
    table_list: list[dict],
    target_namespace: str,
    with_metadata: bool = True,
    with_glossary: bool = True,
):
    """Ingest every table from a DB source directly into Iceberg bronze."""
    from sqlalchemy import text as sqlt

    yield _emit("start", f"Starting ingest of {len(table_list)} table(s) from '{source_name}' (id={source_id})", 0)

    ingested, failed = 0, 0
    total_rows = 0
    glossary_terms = 0
    total = len(table_list)

    for i, tbl in enumerate(table_list):
        schema_name = tbl.get("schema", "public")
        table_name  = tbl.get("table") or tbl.get("name", "")
        pct = int((i / total) * 90)

        yield _emit("log", f"Ingesting {schema_name}.{table_name} ...", pct)

        try:
            canonical_type = canonical_source_type(source_type)
            quality_profile = _quality_profile_for_source(canonical_type)
            target = bronze_table_name(canonical_type, source_name, table_name)

            engine = await asyncio.to_thread(db_service.get_engine, source_name)
            def _fetch_data():
                with engine.connect() as conn:
                    res = conn.execute(sqlt(f'SELECT * FROM "{schema_name}"."{table_name}"'))
                    columns = list(res.keys())
                    rows = res.fetchall()
                    return columns, rows
            
            columns, rows = await asyncio.to_thread(_fetch_data)

            if not rows:
                yield _emit("log", f"  {table_name}: 0 rows — skipped", pct)
                continue

            clean_cols = [_clean_col(c) for c in columns]
            arrow_t = pa.table({cc: [r[i2] for r in rows] for i2, cc in enumerate(clean_cols)})
            df_preview = arrow_t.to_pandas()
            sample_map = {col: _sample_values(df_preview[col]) for col in clean_cols}

            now = datetime.now(timezone.utc)
            n   = len(rows)
            hashes = _record_hashes_from_arrow(arrow_t)
            arrow_t = (arrow_t
                .append_column(pa.field("_source_database", pa.string()), pa.array([source_name] * n))
                .append_column(pa.field("_source_table",   pa.string()), pa.array([table_name]  * n))
                .append_column(pa.field("_source_type", pa.string()), pa.array([canonical_type] * n))
                .append_column(pa.field("_source_name", pa.string()), pa.array([source_name] * n))
                .append_column(pa.field("_source_path_or_table", pa.string()), pa.array([f"{schema_name}.{table_name}"] * n))
                .append_column(pa.field("_ingest_mode", pa.string()), pa.array(["batch"] * n))
                .append_column(pa.field("_quality_profile", pa.string()), pa.array([quality_profile] * n))
                .append_column(pa.field("_record_hash", pa.string()), hashes)
                .append_column(pa.field("_ingested_at", pa.timestamp("us", tz="UTC")), pa.array([now] * n))
            )

            iceberg_service.ensure_namespace(target_namespace)
            ok = iceberg_service.write_arrow_to_table(target_namespace, target, arrow_t, overwrite=True)

            if ok:
                yield _emit("log", f"  ✓ {target_namespace}.{target} — {n:,} rows", pct)
                glossary_terms += await asyncio.to_thread(
                    _persist_metadata_and_glossary,
                    target_table=f"{target_namespace}.{target}",
                    source_name=source_name,
                    col_names=clean_cols,
                    col_types=[str(arrow_t.schema.field(c).type) for c in clean_cols],
                    sample_map=sample_map,
                    with_metadata=with_metadata,
                    with_glossary=with_glossary,
                )
                ingested += 1
                total_rows += int(n)
            else:
                yield _emit("log", f"  ✗ {table_name}: Iceberg write failed", pct)
                failed += 1

        except Exception as e:
            yield _emit("log", f"  ✗ {table_name}: {e}", pct)
            failed += 1

        await asyncio.sleep(0)  # yield control so SSE flushes

    result = {
        "table_count":   ingested,
        "total_rows":    total_rows,
        "ingested":      ingested,
        "failed":        failed,
        "source_id":     source_id,
        "source":        source_name,
        "namespace":     target_namespace,
        "glossary_terms_generated": glossary_terms,
    }
    if ingested == 0 and total > 0:
        msg = f"Ingest failed: 0/{total} tables written to {target_namespace}"
        yield _emit("error", msg, 100, result=result)
        return
    yield _emit("done", f"Ingested {ingested}/{total} table(s)", 100, result=result)


# ── Direct file ingest (no LLM) ─────────────────────────────────────────────────

async def _stream_file_ingest(
    source_id: str,
    source_name: str,
    file_paths: list[Path],
    target_namespace: str,
    extract_with_llm: bool = False,
    model: Optional[str] = None,
    with_metadata: bool = True,
    with_glossary: bool = True,
):
    """Ingest every file directly into Iceberg bronze."""
    yield _emit("start", f"Starting ingest of {len(file_paths)} file(s) from '{source_name}' (id={source_id})", 0)

    ingested, failed = 0, 0
    total_rows = 0
    glossary_terms = 0
    total = len(file_paths)

    for i, file_path in enumerate(file_paths):
        pct = int((i / total) * 90)
        fname = file_path.name
        yield _emit("log", f"Reading {fname} ...", pct)

        try:
            file_fmt = detect_format(fname)
            source_type = canonical_source_type(file_fmt)
            quality_profile = _quality_profile_for_source(source_type)
            target = bronze_table_name(source_type, source_name, file_path.stem)

            result = file_service.read_file(
                str(file_path),
                ollama_url=settings.ollama_base_url,
                ollama_model=model or settings.ollama_model,
                extract_text_with_llm=extract_with_llm,
            )
            arrow_table: pa.Table = result["table"]

            if arrow_table.num_rows == 0:
                yield _emit("log", f"  {fname}: 0 rows — skipped", pct)
                continue

            clean_names = [_clean_col(c) for c in arrow_table.column_names]
            arrow_table = arrow_table.rename_columns(clean_names)
            df_preview = arrow_table.to_pandas()
            sample_map = {col: _sample_values(df_preview[col]) for col in clean_names}

            now = datetime.now(timezone.utc)
            n   = arrow_table.num_rows
            hashes = _record_hashes_from_arrow(arrow_table)
            arrow_table = (arrow_table
                .append_column(pa.field("_source_file",  pa.string()), pa.array([fname]        * n))
                .append_column(pa.field("_source_name",  pa.string()), pa.array([source_name]  * n))
                .append_column(pa.field("_source_type", pa.string()), pa.array([source_type] * n))
                .append_column(pa.field("_source_path_or_table", pa.string()), pa.array([str(file_path)] * n))
                .append_column(pa.field("_ingest_mode", pa.string()), pa.array(["batch"] * n))
                .append_column(pa.field("_quality_profile", pa.string()), pa.array([quality_profile] * n))
                .append_column(pa.field("_record_hash", pa.string()), hashes)
                .append_column(pa.field("_ingested_at",  pa.timestamp("us", tz="UTC")), pa.array([now] * n))
            )

            iceberg_service.ensure_namespace(target_namespace)
            ok = iceberg_service.write_arrow_to_table(target_namespace, target, arrow_table, overwrite=True)

            if ok:
                # Register as a persistent source connection if not already registered
                existing = db_service.list_source_connections()
                already  = any(s.get("file_path") == str(file_path) for s in existing)
                if not already:
                    src_id  = str(uuid.uuid4())[:8]
                    src_dir = FILE_SOURCES_DIR / src_id
                    src_dir.mkdir(parents=True, exist_ok=True)
                    dest = src_dir / fname
                    shutil.copy2(str(file_path), str(dest))
                    db_service.save_source_connection({
                        "id":          src_id,
                        "name":        file_path.stem,
                        "source_type": detect_format(fname),
                        "host":        None,
                        "port":        None,
                        "database":    None,
                        "username":    None,
                        "password":    None,
                        "file_path":   str(dest),
                        "api_url":     None,
                    })

                yield _emit("log", f"  ✓ {target_namespace}.{target} — {n:,} rows", pct)
                glossary_terms += await asyncio.to_thread(
                    _persist_metadata_and_glossary,
                    target_table=f"{target_namespace}.{target}",
                    source_name=source_name,
                    col_names=clean_names,
                    col_types=[str(arrow_table.schema.field(c).type) for c in clean_names],
                    sample_map=sample_map,
                    with_metadata=with_metadata,
                    with_glossary=with_glossary,
                )
                ingested += 1
                total_rows += int(n)
            else:
                yield _emit("log", f"  ✗ {fname}: Iceberg write failed", pct)
                failed += 1

        except Exception as e:
            yield _emit("log", f"  ✗ {fname}: {e}", pct)
            failed += 1

        await asyncio.sleep(0)

    result = {
        "table_count":   ingested,
        "total_rows":    total_rows,
        "ingested":      ingested,
        "failed":        failed,
        "source_id":     source_id,
        "source":        source_name,
        "namespace":     target_namespace,
        "glossary_terms_generated": glossary_terms,
    }
    if ingested == 0 and total > 0:
        msg = f"Ingest failed: 0/{total} files written to {target_namespace}"
        yield _emit("error", msg, 100, result=result)
        return
    yield _emit("done", f"Ingested {ingested}/{total} file(s)", 100, result=result)


# ── API endpoints ───────────────────────────────────────────────────────────────

@router.post("/run")
async def run_db_ingest(body: DBIngestRequest):
    conn = await asyncio.to_thread(db_service.get_source_connection, body.source_id)
    if not conn:
        raise HTTPException(404, f"Source {body.source_id!r} not found")

    requested_name = (body.source_name or "").strip()
    if requested_name and str(conn.get("name", "")).strip().lower() != requested_name.lower():
        raise HTTPException(
            409,
            f"Selected source mismatch: id={body.source_id!r} resolves to {conn.get('name')!r}, "
            f"but source_name={requested_name!r}. Please reselect source and retry.",
        )

    # Resolve source from source_id (authoritative).
    source_name = conn["name"]
    source_type = canonical_source_type(conn.get("source_type", ""))
    resolved_source_id = str(conn.get("id", body.source_id))
    requested_source_name = (body.source_name or "").strip() or "<not-provided>"
    logger_msg = f"Ingest request resolved source_id={body.source_id} body.source_name={body.source_name!r} -> source_name={source_name!r} source_type={source_type!r}"
    # Keep as print for immediate local visibility in backend logs.
    print(logger_msg, flush=True)

    # File source — ingest file directly
    if source_type in _FILE_SOURCE_TYPES:
        fp = conn.get("file_path", "")
        if not fp or not Path(fp).exists():
            raise HTTPException(400, f"File not found: {fp}")

        async def file_stream():
            yield _emit(
                "log",
                f"Source mapping: requested(id={body.source_id}, name={requested_source_name}) -> resolved(id={resolved_source_id}, name={source_name})",
                0,
            )
            async for chunk in _stream_file_ingest(
                source_id=body.source_id,
                source_name=source_name,
                file_paths=[Path(fp)],
                target_namespace=body.target_namespace,
                extract_with_llm=(source_type in {"text", "image"}),
                model=body.model,
                with_metadata=body.with_metadata,
                with_glossary=body.with_glossary,
            ):
                yield chunk

        return StreamingResponse(file_stream(), media_type="text/event-stream")

    # DB source — fetch table list then ingest
    try:
        all_tables = await asyncio.to_thread(db_service.get_tables, source_name)
    except Exception as e:
        raise HTTPException(400, f"Cannot connect to source '{source_name}': {e}")

    if body.tables:
        selected = set(body.tables)
        table_list = [
            t for t in all_tables
            if t.get("table") in selected
            or t.get("name") in selected
            or t.get("full_name") in selected
        ]
    else:
        table_list = all_tables

    if not table_list:
        raise HTTPException(400, f"No tables found in source '{source_name}'")

    async def db_stream():
        yield _emit(
            "log",
            f"Source mapping: requested(id={body.source_id}, name={requested_source_name}) -> resolved(id={resolved_source_id}, name={source_name})",
            0,
        )
        async for chunk in _stream_db_ingest(
            source_id=body.source_id,
            source_name=source_name,
            source_type=source_type or "postgresql",
            table_list=table_list,
            target_namespace=body.target_namespace,
            with_metadata=body.with_metadata,
            with_glossary=body.with_glossary,
        ):
            yield chunk

    return StreamingResponse(db_stream(), media_type="text/event-stream")


@router.post("/run-files")
async def run_file_ingest(body: FileIngestRequest):
    session_dir = UPLOAD_DIR / body.session_id
    if not session_dir.exists():
        raise HTTPException(404, f"Upload session {body.session_id!r} not found")

    if body.files:
        file_paths = [session_dir / f for f in body.files if (session_dir / f).exists()]
    else:
        file_paths = [f for f in sorted(session_dir.iterdir()) if f.is_file() and not f.name.startswith(".")]

    if not file_paths:
        raise HTTPException(400, "No files found in upload session")

    async def stream():
        try:
            async for chunk in _stream_file_ingest(
                source_id=body.session_id,
                source_name=body.source_name,
                file_paths=file_paths,
                target_namespace=body.target_namespace,
                extract_with_llm=body.extract_with_llm,
                model=body.model,
            ):
                yield chunk
        finally:
            shutil.rmtree(str(session_dir), ignore_errors=True)

    return StreamingResponse(stream(), media_type="text/event-stream")


# ── Info endpoints ──────────────────────────────────────────────────────────────

@router.get("/bronze/tables")
async def list_bronze_tables():
    try:
        tables = iceberg_service.list_tables("bronze")
        return {"tables": tables, "total": len(tables)}
    except Exception as e:
        raise HTTPException(500, str(e))


@router.get("/metadata")
async def get_metadata():
    return {"metadata": db_service.get_metadata()}


@router.get("/glossary")
async def get_glossary():
    return {"glossary": db_service.get_glossary()}


@router.get("/runs")
async def list_runs():
    runs = db_service.list_agent_runs(agent_type="ingest", limit=20)
    return {"runs": runs}


@router.get("/supported-formats")
async def supported_formats():
    return {
        "tabular": [".csv", ".tsv", ".parquet", ".pq", ".avro", ".json", ".jsonl", ".ndjson", ".xlsx", ".xls"],
        "text":    [".txt"],
        "image":   [".png", ".jpg", ".jpeg", ".tiff", ".tif", ".bmp", ".gif", ".webp"],
        "all":     sorted(ALL_SUPPORTED),
    }
