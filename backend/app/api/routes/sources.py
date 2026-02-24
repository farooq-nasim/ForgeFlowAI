"""Source connection management routes — databases AND file sources.

Route ordering is critical in FastAPI: static paths MUST come before parameterised
paths to avoid the param catching the static segment.

Order:
  GET    /sources                                   (list)
  POST   /sources                                   (create DB source)
  POST   /sources/upload-file                       (create file source)  ← before /{id}
  GET    /sources/bronze/tables                     (bronze viewer)       ← before /{id}
  DELETE /sources/bronze/tables/{name}              (drop bronze table)   ← before /{id}
  GET    /sources/bronze/tables/{name}/metadata     (col meta + glossary) ← before /{id}
  GET    /sources/bronze/tables/{name}/preview                            ← before /{id}
  GET    /sources/{source_id}                       (get one)
  POST   /sources/{source_id}/test
  GET    /sources/{source_id}/tables
  GET    /sources/{source_id}/preview
  DELETE /sources/{source_id}
"""
import shutil
import uuid
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import text

from app.models.schemas import SourceConnectionCreate
from app.services.database import get_db_service
from app.services.file_ingest_service import ALL_SUPPORTED, detect_format, get_file_service
from app.services.iceberg import get_iceberg_service

router          = APIRouter(prefix="/api/v1/sources", tags=["sources"])
db_service      = get_db_service()
file_svc        = get_file_service()
iceberg_service = get_iceberg_service()
logger          = logging.getLogger(__name__)


class TableMetadataPayload(BaseModel):
    description: str | None = None
    owner: str | None = None
    domain: str | None = None
    tags: list[str] = Field(default_factory=list)
    transformation_rules: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class TableQueryPayload(BaseModel):
    query: str
    limit: int = 200

# Persistent directory for file sources (survives restarts)
FILE_SOURCES_DIR = Path.home() / ".meridianflowai" / "file_sources"
FILE_SOURCES_DIR.mkdir(parents=True, exist_ok=True)

_FILE_TYPES = {"csv", "parquet", "json", "jsonl", "avro", "excel", "text", "image"}


def _scan_local_file_sources() -> list[dict[str, Any]]:
    """Discover file sources from disk so uploads survive DB metadata outages/resets."""
    out: list[dict[str, Any]] = []
    for src_dir in sorted(FILE_SOURCES_DIR.iterdir(), key=lambda p: p.name):
        if not src_dir.is_dir():
            continue
        files = sorted([p for p in src_dir.iterdir() if p.is_file()], key=lambda p: p.stat().st_mtime, reverse=True)
        if not files:
            continue
        fp = files[0]
        stat = fp.stat()
        out.append({
            "id": src_dir.name,
            "name": fp.stem,
            "source_type": detect_format(fp.name),
            "host": None,
            "port": None,
            "database": None,
            "username": None,
            "file_path": str(fp),
            "api_url": None,
            "status": "local_only",
            "created_at": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
            "last_tested": None,
        })
    return out


def _merge_sources(db_sources: list[dict[str, Any]], local_sources: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen_ids = {str(s.get("id")) for s in db_sources}
    seen_paths = {str(s.get("file_path")) for s in db_sources if s.get("file_path")}
    merged = list(db_sources)
    for s in local_sources:
        sid = str(s.get("id"))
        fp = str(s.get("file_path") or "")
        if sid in seen_ids:
            continue
        if fp and fp in seen_paths:
            continue
        merged.append(s)
    return merged


def _get_source_connection_with_fallback(source_id: str) -> dict[str, Any] | None:
    conn = db_service.get_source_connection(source_id)
    if conn:
        return conn
    for s in _scan_local_file_sources():
        if str(s.get("id")) == source_id:
            return s
    return None


# ═══════════════════════════════════════════════════════════════════════════════
# COLLECTION ENDPOINTS (no path params — must come first)
# ═══════════════════════════════════════════════════════════════════════════════

@router.get("")
async def list_sources():
    """List all configured source connections (databases + file sources)."""
    local_sources = _scan_local_file_sources()
    try:
        db_sources = db_service.list_source_connections()
    except Exception:
        db_sources = []
    conns = _merge_sources(db_sources, local_sources)
    return {"sources": conns, "total": len(conns)}


@router.post("", status_code=201)
async def create_source(body: SourceConnectionCreate):
    """Add a new database source connection."""
    conn_id = str(uuid.uuid4())[:8]
    db_service.save_source_connection({
        "id":          conn_id,
        "name":        body.name,
        "source_type": body.source_type.value,
        "host":        body.host,
        "port":        body.port,
        "database":    body.database,
        "username":    body.username,
        "password":    body.password,
        "file_path":   body.file_path,
        "api_url":     body.api_url,
    })
    # Register engine immediately for PostgreSQL/MySQL
    if body.source_type.value == "postgresql" and body.host:
        url = f"postgresql://{body.username}:{body.password}@{body.host}:{body.port or 5432}/{body.database}"
        db_service.add_dynamic_engine(body.name, url)
    elif body.source_type.value == "mysql" and body.host:
        url = f"mysql+pymysql://{body.username}:{body.password}@{body.host}:{body.port or 3306}/{body.database}"
        db_service.add_dynamic_engine(body.name, url)
    return {"id": conn_id, "name": body.name, "status": "created"}


@router.post("/upload-file", status_code=201)
async def upload_file_source(
    file: UploadFile = File(...),
    name: str = "",
):
    """Upload a file (CSV, Parquet, JSON, Excel, etc.) as a persistent source.

    Stored at ~/.meridianflowai/file_sources/<id>/<filename> and registered
    in the warehouse as a source_connection (source_type = csv/parquet/json/…).
    """
    src_dir: Path | None = None
    try:
        fname = file.filename or "upload.bin"
        ext   = Path(fname).suffix.lower()
        if ext not in ALL_SUPPORTED:
            raise HTTPException(400, f"Unsupported file type: {ext}. Supported: {sorted(ALL_SUPPORTED)}")

        fmt     = detect_format(fname)
        src_id  = str(uuid.uuid4())[:12]
        src_dir = FILE_SOURCES_DIR / src_id
        src_dir.mkdir(parents=True, exist_ok=True)
        dest    = src_dir / fname

        with open(str(dest), "wb") as f:
            shutil.copyfileobj(file.file, f)

        size = dest.stat().st_size
        src_name = name.strip() or Path(fname).stem

        # Do not parse file during upload; native Arrow/DuckDB parsing is done on-demand
        # via explicit preview/test actions to keep source registration stable.
        extra: dict[str, Any] = {}

        warning: str | None = None
        try:
            db_service.save_source_connection({
                "id":          src_id,
                "name":        src_name,
                "source_type": fmt,
                "host":        None, "port": None, "database": None,
                "username":    None, "password": None,
                "file_path":   str(dest),
                "api_url":     None,
            })
        except Exception as e:
            # Keep the file source on disk and expose via fallback listing.
            logger.exception("Failed to register file source in warehouse metadata")
            warning = f"metadata registration failed: {e}"

        payload = {"id": src_id, "name": src_name, "source_type": fmt, "file_path": str(dest),
                   "size_bytes": size, "status": "created_local_only" if warning else "created", **extra}
        if warning:
            payload["warning"] = warning
        return payload
    except HTTPException:
        if src_dir:
            shutil.rmtree(str(src_dir), ignore_errors=True)
        raise
    except Exception as e:
        if src_dir:
            shutil.rmtree(str(src_dir), ignore_errors=True)
        logger.exception("upload_file_source failed")
        raise HTTPException(500, f"File source upload failed: {e}")


# ── Bronze Viewer — Iceberg-native (static paths — MUST come before /{source_id}) ──

@router.get("/bronze/tables")
async def list_bronze_tables(namespace: str = "bronze"):
    """List all tables in the given Iceberg namespace (default: bronze).

    The Bronze layer lives entirely in the Iceberg lakehouse (Parquet files).
    PostgreSQL is never queried for data — only for operational metadata.
    Pass ?namespace=<name> to browse custom namespaces (e.g. bronze_staging).
    """
    try:
        tables = iceberg_service.list_tables_fs(namespace)
        return {"tables": tables, "total": len(tables), "namespace": namespace}
    except Exception as e:
        raise HTTPException(500, str(e))


@router.delete("/bronze/tables/{table_name}", status_code=200)
async def delete_bronze_table(table_name: str, purge: bool = True, namespace: str = "bronze"):
    """Drop an Iceberg table from any namespace.

    When purge=True (default) the Parquet data files on disk are also removed.
    Pass ?namespace=silver (or gold, etc.) when deleting from non-bronze layers.
    """
    result = iceberg_service.drop_table(namespace, table_name, purge=purge)
    if not result["ok"]:
        raise HTTPException(404, result.get("error", "Drop failed"))
    return result


@router.get("/bronze/tables/{table_name}/metadata")
async def get_bronze_table_metadata(table_name: str, namespace: str = "bronze"):
    """Return column metadata + glossary entries for an Iceberg table in any namespace.

    Column metadata comes from public.metadata_catalog (saved by IngestAgent).
    Glossary terms come from public.business_glossary (also saved by IngestAgent).
    The Iceberg schema is always included as the authoritative column list.
    Pass ?namespace=silver (or gold, etc.) for non-bronze layers.
    """
    # 1. Iceberg schema — authoritative columns
    cols = iceberg_service.get_columns_fs(namespace, table_name)
    if not cols:
        raise HTTPException(404, f"Table '{table_name}' not found in namespace '{namespace}'")

    # 2. Column metadata from warehouse
    col_meta: list[dict] = []
    try:
        engine = db_service.get_engine("warehouse")
        with engine.connect() as con:
            rows = con.execute(
                text("""
                    SELECT column_name, data_type, description, is_primary_key,
                           is_nullable, sample_values
                    FROM   public.metadata_catalog
                    WHERE  table_name = :tbl
                    ORDER  BY column_name
                """),
                {"tbl": table_name},
            ).fetchall()
        col_meta = [
            {
                "column_name":    r[0],
                "data_type":      r[1],
                "description":    r[2],
                "is_primary_key": r[3],
                "is_nullable":    r[4],
                "sample_values":  r[5] if r[5] else [],
            }
            for r in rows
        ]
    except Exception:
        col_meta = []

    # 3. Glossary terms related to this table
    glossary: list[dict] = []
    try:
        engine = db_service.get_engine("warehouse")
        with engine.connect() as con:
            grow = con.execute(
                text("""
                    SELECT term, definition, source_column, data_type, examples, related_terms
                    FROM   public.business_glossary
                    WHERE  source_table = :tbl
                    ORDER  BY term
                """),
                {"tbl": table_name},
            ).fetchall()
        glossary = [
            {
                "term":          g[0],
                "definition":    g[1],
                "source_column": g[2],
                "data_type":     g[3],
                "examples":      g[4] if g[4] else [],
                "related_terms": g[5] if g[5] else [],
            }
            for g in grow
        ]
    except Exception:
        glossary = []

    return {
        "table":    table_name,
        "namespace": namespace,
        "columns":  cols,       # [{name, type}] from Iceberg schema
        "col_meta": col_meta,   # [{column_name, description, …}] from metadata_catalog
        "glossary": glossary,   # [{term, definition, …}] from business_glossary
        "table_metadata": db_service.get_table_metadata_profile(namespace, table_name),
    }


@router.get("/bronze/tables/{table_name}/preview")
async def preview_bronze_table(table_name: str, limit: int = 100, namespace: str = "bronze"):
    """Return columns + sample rows from an Iceberg table for the data viewer.

    Reads Parquet files directly via DuckDB — fast, no full scan for small limits.
    Pass ?namespace=silver (or gold, etc.) for non-bronze layers.
    """
    try:
        cols  = iceberg_service.get_columns_fs(namespace, table_name)
        rows  = iceberg_service.get_sample_fs(namespace, table_name, limit=limit)
        total = iceberg_service.get_row_count_fs(namespace, table_name)
        if not cols and total == 0:
            raise HTTPException(404, f"Table '{table_name}' not found in namespace '{namespace}'")
        return {
            "table":   table_name,
            "schema":  namespace,
            "storage": "iceberg",
            "columns": cols,
            "rows":    rows,
            "total":   total,
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(400, str(e))


@router.put("/bronze/tables/{table_name}/table-metadata")
async def upsert_table_metadata(
    table_name: str,
    payload: TableMetadataPayload,
    namespace: str = "bronze",
):
    cols = iceberg_service.get_columns_fs(namespace, table_name)
    if not cols:
        raise HTTPException(404, f"Table '{table_name}' not found in namespace '{namespace}'")

    saved = db_service.upsert_table_metadata_profile(
        namespace=namespace,
        table_name=table_name,
        description=payload.description,
        owner=payload.owner,
        domain=payload.domain,
        tags=payload.tags,
        transformation_rules=payload.transformation_rules,
        metadata=payload.metadata,
    )
    return {"status": "saved", "table_metadata": saved}


@router.post("/bronze/tables/{table_name}/query")
async def query_bronze_table(
    table_name: str,
    payload: TableQueryPayload,
    namespace: str = "bronze",
):
    try:
        return iceberg_service.query_table_fs(
            namespace=namespace,
            table_name=table_name,
            query=payload.query,
            limit=max(1, min(int(payload.limit), 2000)),
        )
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(500, str(e))


# ═══════════════════════════════════════════════════════════════════════════════
# PARAMETERISED ENDPOINTS (/{source_id} — must come AFTER static paths)
# ═══════════════════════════════════════════════════════════════════════════════

@router.get("/{source_id}")
async def get_source(source_id: str):
    conn = _get_source_connection_with_fallback(source_id)
    if not conn:
        raise HTTPException(404, "Source not found")
    return conn


@router.post("/{source_id}/test")
async def test_source(source_id: str):
    """Test connectivity / readability of a source."""
    conn = _get_source_connection_with_fallback(source_id)
    if not conn:
        raise HTTPException(404, "Source not found")

    st = conn.get("source_type", "")
    if st in _FILE_TYPES:
        fp = conn.get("file_path", "")
        if not fp or not Path(fp).exists():
            return {"status": "error", "message": f"File not found: {fp}"}
        info = file_svc.get_file_info(fp)
        return {
            "status": "ok",
            "message": f"File accessible ({info['format']}, {info['size_bytes']} bytes)",
        }

    return db_service.test_connection(conn["name"])


@router.get("/{source_id}/tables")
async def list_source_tables(source_id: str):
    """List tables in a DB source; for file sources return the schema."""
    conn = _get_source_connection_with_fallback(source_id)
    if not conn:
        raise HTTPException(404, "Source not found")

    st = conn.get("source_type", "")
    if st in _FILE_TYPES:
        fp = conn.get("file_path", "")
        if not fp or not Path(fp).exists():
            return {"source": conn["name"], "tables": []}
        info = file_svc.get_file_info(fp)
        return {
            "source": conn["name"],
            "tables": [{
                "schema": "file",
                "table": Path(fp).stem,
                "full_name": Path(fp).stem,
                "rows": None,
                "columns": [],
                "format": info["format"],
                "size_bytes": info["size_bytes"],
            }],
        }

    try:
        tables = db_service.get_tables(conn["name"])
        return {"source": conn["name"], "tables": tables}
    except Exception as e:
        raise HTTPException(400, str(e))


@router.get("/{source_id}/preview")
async def preview_file_source(source_id: str, limit: int = 50):
    """Preview rows for a file source — returns columns + rows for the data grid."""
    conn = _get_source_connection_with_fallback(source_id)
    if not conn:
        raise HTTPException(404, "Source not found")
    fp = conn.get("file_path", "")
    if not fp or not Path(fp).exists():
        raise HTTPException(404, "File not found on disk")
    try:
        result = file_svc.read_file(fp, max_rows=limit)
        return {
            "source":  conn["name"], "format": result["format"],
            "columns": result["columns"],
            "rows":    result["preview"][:limit],
            "total":   result["rows"],
        }
    except Exception as e:
        raise HTTPException(400, str(e))


@router.delete("/{source_id}", status_code=204)
async def delete_source(source_id: str):
    conn = _get_source_connection_with_fallback(source_id)
    # Also clean up the file from disk
    if conn:
        fp = conn.get("file_path", "")
        st = conn.get("source_type", "")
        if fp and st in _FILE_TYPES:
            src_dir = Path(fp).parent
            if src_dir.parent == FILE_SOURCES_DIR:
                shutil.rmtree(str(src_dir), ignore_errors=True)
    try:
        engine = db_service.get_engine("warehouse")
        with engine.connect() as c:
            c.execute(text("DELETE FROM public.source_connections WHERE id=:id"), {"id": source_id})
            c.commit()
    except Exception:
        # If warehouse metadata is unavailable, local file cleanup above is still applied.
        pass
    return None
