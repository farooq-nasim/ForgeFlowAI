"""Iceberg lakehouse service for MeridianFlowAI.

Bronze, Silver, Gold data all lives here as Parquet files in the Iceberg
warehouse. PostgreSQL is used ONLY for operational metadata (glossary,
agent runs, source connections) — never for data copies.

DuckDB is used as the query engine for fast reads against Parquet files
without loading the entire table into memory.
"""
import logging
import re
import threading
from pathlib import Path
from typing import Any, Optional

import pyarrow as pa

from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


class IcebergService:
    """Wraps PyIceberg catalog operations for the local SQLite-backed lakehouse."""

    def __init__(self):
        self._catalog = None
        self._duck_lock = threading.RLock()

    # ── Catalog ───────────────────────────────────────────────────────────────

    def catalog(self):
        """Lazy-load the Iceberg catalog."""
        if self._catalog is None:
            from pyiceberg.catalog import load_catalog
            self._catalog = load_catalog(
                settings.iceberg_catalog_name,
                **{
                    "uri":       f"sqlite:///{settings.iceberg_catalog}",
                    "warehouse": settings.iceberg_warehouse,
                    "py-io-impl": settings.iceberg_file_io_impl,
                }
            )
            logger.info(f"Iceberg catalog loaded: {settings.iceberg_catalog}")
        return self._catalog
    def _duck_conn(self):
        """Create a short-lived DuckDB connection for a single query.

        Keep connection setup minimal. Installing/loading extensions per call has
        caused intermittent native crashes on macOS in long-running sessions.
        """
        import duckdb
        duck = duckdb.connect(config={"threads": "1"})
        return duck

    def _duck_fetchall(self, sql: str):
        with self._duck_lock:
            duck = self._duck_conn()
            try:
                return duck.execute(sql).fetchall()
            finally:
                duck.close()

    def _duck_fetchone(self, sql: str):
        with self._duck_lock:
            duck = self._duck_conn()
            try:
                return duck.execute(sql).fetchone()
            finally:
                duck.close()

    def _duck_fetchdf(self, sql: str):
        with self._duck_lock:
            duck = self._duck_conn()
            try:
                return duck.execute(sql).fetchdf()
            finally:
                duck.close()

    def _table_data_glob(self, namespace: str, table_name: str) -> Optional[str]:
        """Return parquet glob path for a table directory without using PyIceberg."""
        ns_dir = Path(settings.iceberg_warehouse) / namespace
        tbl_dir = ns_dir / table_name
        if not tbl_dir.exists() or not tbl_dir.is_dir():
            return None
        data_dir = tbl_dir / "data"
        if data_dir.exists():
            return str(data_dir / "**" / "*.parquet")
        return str(tbl_dir / "**" / "*.parquet")

    def query_table_fs(
        self,
        namespace: str,
        table_name: str,
        query: str,
        limit: int = 200,
    ) -> dict[str, Any]:
        """Execute a read-only SQL query against one Iceberg table via DuckDB."""
        parquet_glob = self._table_data_glob(namespace, table_name)
        if not parquet_glob:
            raise ValueError(f"Table '{namespace}.{table_name}' not found")

        sql = (query or "").strip()
        if not sql:
            raise ValueError("Query cannot be empty")
        if sql.endswith(";"):
            sql = sql[:-1].strip()
        sql_l = sql.lower()
        if ";" in sql:
            raise ValueError("Multiple SQL statements are not allowed")
        if not (sql_l.startswith("select") or sql_l.startswith("with")):
            raise ValueError("Only SELECT/CTE read-only queries are allowed")

        blocked = (
            "insert", "update", "delete", "drop", "alter", "create", "attach",
            "detach", "copy", "pragma", "call", "install", "load", "vacuum",
            "transaction", "merge", "truncate",
        )
        if any(re.search(rf"\b{kw}\b", sql_l) for kw in blocked):
            raise ValueError("Only read-only SQL is allowed")

        safe_sql = sql.replace("__table__", "__meridian_table")
        if limit > 0:
            safe_sql = f"SELECT * FROM ({safe_sql}) q LIMIT {int(limit)}"

        escaped_glob = parquet_glob.replace("'", "''")
        escaped_table = table_name.replace('"', '""')
        with self._duck_lock:
            duck = self._duck_conn()
            try:
                duck.execute(
                    f"CREATE OR REPLACE TEMP VIEW __meridian_table AS SELECT * FROM read_parquet('{escaped_glob}')"
                )
                duck.execute(
                    f'CREATE OR REPLACE TEMP VIEW "{escaped_table}" AS SELECT * FROM __meridian_table'
                )
                df = duck.execute(safe_sql).fetchdf()
                rows = df.to_dict(orient="records")
                return {
                    "namespace": namespace,
                    "table": table_name,
                    "columns": list(df.columns),
                    "rows": rows,
                    "row_count": len(rows),
                    "limit": int(limit),
                    "query": sql,
                }
            finally:
                duck.close()

    def _columns_from_parquet_glob(self, parquet_glob: str) -> list[dict[str, str]]:
        rows = self._duck_fetchall(
            f"DESCRIBE SELECT * FROM read_parquet('{parquet_glob}')"
        )
        return [{"name": str(r[0]), "type": str(r[1])} for r in rows]

    def list_tables_fs(self, namespace: str) -> list[dict[str, Any]]:
        """List tables using filesystem+DuckDB only (avoids PyArrow/PyIceberg reads)."""
        ns_dir = Path(settings.iceberg_warehouse) / namespace
        if not ns_dir.exists() or not ns_dir.is_dir():
            return []

        tables: list[dict[str, Any]] = []
        for tbl_dir in sorted([p for p in ns_dir.iterdir() if p.is_dir()], key=lambda p: p.name):
            table_name = tbl_dir.name
            parquet_glob = self._table_data_glob(namespace, table_name)
            if not parquet_glob:
                continue
            try:
                rc_row = self._duck_fetchone(
                    f"SELECT COUNT(*) FROM read_parquet('{parquet_glob}')"
                )
                row_count = int(rc_row[0]) if rc_row else 0
                cols = self._columns_from_parquet_glob(parquet_glob)
            except Exception:
                row_count = 0
                cols = []

            tables.append({
                "namespace": namespace,
                "name": table_name,
                "full_name": f"{namespace}.{table_name}",
                "row_count": row_count,
                "columns": cols,
            })
        return tables

    def get_columns_fs(self, namespace: str, table_name: str) -> list[dict[str, str]]:
        parquet_glob = self._table_data_glob(namespace, table_name)
        if not parquet_glob:
            return []
        try:
            return self._columns_from_parquet_glob(parquet_glob)
        except Exception:
            return []

    def get_row_count_fs(self, namespace: str, table_name: str) -> int:
        parquet_glob = self._table_data_glob(namespace, table_name)
        if not parquet_glob:
            return 0
        try:
            row = self._duck_fetchone(f"SELECT COUNT(*) FROM read_parquet('{parquet_glob}')")
            return int(row[0]) if row else 0
        except Exception:
            return 0

    def get_sample_fs(self, namespace: str, table_name: str, limit: int = 100) -> list[dict[str, Any]]:
        parquet_glob = self._table_data_glob(namespace, table_name)
        if not parquet_glob:
            return []
        try:
            rows = self._duck_fetchdf(
                f"SELECT * FROM read_parquet('{parquet_glob}') LIMIT {int(limit)}"
            )
            return rows.to_dict(orient="records")
        except Exception:
            return []

    # ── Namespace management ───────────────────────────────────────────────────

    def ensure_namespace(self, namespace: str) -> None:
        """Create namespace if it doesn't exist."""
        cat = self.catalog()
        try:
            cat.create_namespace(namespace)
            logger.info(f"Iceberg namespace created: {namespace}")
        except Exception:
            pass  # already exists

    def list_namespaces(self) -> list[str]:
        try:
            return [str(ns[0]) for ns in self.catalog().list_namespaces()]
        except Exception as e:
            logger.error(f"Error listing namespaces: {e}")
            return []

    # ── Table metadata (catalog-only, fast) ───────────────────────────────────

    def table_exists(self, namespace: str, table_name: str) -> bool:
        try:
            self.catalog().load_table(f"{namespace}.{table_name}")
            return True
        except Exception:
            return False

    def get_table_schema(self, namespace: str, table_name: str) -> Optional[dict[str, str]]:
        """Return {column: iceberg_type} from Iceberg schema — no data scan."""
        try:
            tbl = self.catalog().load_table(f"{namespace}.{table_name}")
            return {f.name: str(f.field_type) for f in tbl.schema().fields}
        except Exception as e:
            logger.error(f"Error getting schema for {namespace}.{table_name}: {e}")
            return None

    def get_columns(self, namespace: str, table_name: str) -> list[dict[str, str]]:
        """Return [{name, type}] list from Iceberg schema — no data scan."""
        schema = self.get_table_schema(namespace, table_name)
        if schema is None:
            return []
        return [{"name": k, "type": v} for k, v in schema.items()]

    def get_row_count(self, namespace: str, table_name: str) -> int:
        """Fast row count via DuckDB reading the Parquet data files directly."""
        try:
            parquet_pattern = self._parquet_glob(namespace, table_name)
            if parquet_pattern is None:
                return 0
            result = self._duck_fetchone(f"SELECT COUNT(*) FROM read_parquet('{parquet_pattern}')")
            return int(result[0]) if result else 0
        except Exception:
            # Fallback: full Iceberg scan (slower but always works)
            try:
                tbl = self.catalog().load_table(f"{namespace}.{table_name}")
                return len(tbl.scan().to_arrow())
            except Exception:
                return 0

    def get_sample(
        self, namespace: str, table_name: str, limit: int = 100
    ) -> list[dict[str, Any]]:
        """Read up to `limit` rows from an Iceberg table via DuckDB Parquet scan."""
        try:
            parquet_pattern = self._parquet_glob(namespace, table_name)
            if parquet_pattern is None:
                # Fall back to Iceberg scan API
                return self._sample_via_scan(namespace, table_name, limit)
            rows = self._duck_fetchdf(
                f"SELECT * FROM read_parquet('{parquet_pattern}') LIMIT {limit}"
            )
            return rows.to_dict(orient="records")
        except Exception as e:
            logger.error(f"DuckDB Parquet read failed for {namespace}.{table_name}: {e}")
            return self._sample_via_scan(namespace, table_name, limit)

    def _sample_via_scan(self, namespace: str, table_name: str, limit: int) -> list[dict[str, Any]]:
        """Fallback: use PyIceberg scan API."""
        try:
            tbl = self.catalog().load_table(f"{namespace}.{table_name}")
            arrow = tbl.scan(limit=limit).to_arrow()
            import pandas as pd
            return arrow.to_pandas().head(limit).to_dict(orient="records")
        except Exception as e:
            logger.error(f"Iceberg scan fallback failed for {namespace}.{table_name}: {e}")
            return []

    def _parquet_glob(self, namespace: str, table_name: str) -> Optional[str]:
        """Return a glob pattern covering all Parquet data files for a table."""
        import os
        from pathlib import Path
        try:
            tbl = self.catalog().load_table(f"{namespace}.{table_name}")
            # PyIceberg table location is like file:///path/to/warehouse/ns/tbl
            location = tbl.location()
            if location.startswith("file://"):
                location = location[7:]
            data_dir = Path(location) / "data"
            if data_dir.exists():
                parquets = list(data_dir.rglob("*.parquet"))
                if parquets:
                    return str(data_dir / "**" / "*.parquet")
            # Some older PyIceberg versions put parquet directly under location
            parquets = list(Path(location).rglob("*.parquet"))
            if parquets:
                return str(Path(location) / "**" / "*.parquet")
            return None
        except Exception:
            return None

    # ── Table listing (for namespace viewers) ─────────────────────────────────

    def list_tables(self, namespace: str) -> list[dict[str, Any]]:
        """List tables in a namespace with schema and fast row counts."""
        # Prefer filesystem listing for runtime stability on macOS native stacks.
        try:
            tables_fs = self.list_tables_fs(namespace)
            if tables_fs:
                return tables_fs
        except Exception:
            pass
        try:
            cat = self.catalog()
            identifiers = cat.list_tables(namespace)
            tables = []
            for ident in identifiers:
                table_name = ident[-1] if isinstance(ident, tuple) else str(ident)
                cols = self.get_columns(namespace, table_name)
                rc   = self.get_row_count(namespace, table_name)
                tables.append({
                    "namespace":  namespace,
                    "name":       table_name,
                    "full_name":  f"{namespace}.{table_name}",
                    "row_count":  rc,
                    "columns":    cols,
                })
            return tables
        except Exception as e:
            logger.error(f"Error listing Iceberg tables in {namespace}: {e}")
            return []

    # ── Drop table ────────────────────────────────────────────────────────────

    def drop_table(self, namespace: str, table_name: str, purge: bool = True) -> dict[str, Any]:
        """Drop an Iceberg table and optionally delete its Parquet data files.

        Returns {"ok": True} on success or {"ok": False, "error": "..."} on failure.
        When purge=True the data directory under the warehouse is removed from disk.
        """
        import shutil
        from pathlib import Path
        full = f"{namespace}.{table_name}"
        try:
            if not self.table_exists(namespace, table_name):
                return {"ok": False, "error": f"Table {full!r} does not exist"}

            deleted_files: list[str] = []
            if purge:
                try:
                    tbl = self.catalog().load_table(full)
                    location = tbl.location()
                    if location.startswith("file://"):
                        location = location[7:]
                    loc_path = Path(location)
                    if loc_path.exists():
                        shutil.rmtree(str(loc_path), ignore_errors=True)
                        deleted_files.append(str(loc_path))
                        logger.info(f"Purged data directory: {loc_path}")
                except Exception as pe:
                    logger.warning(f"Could not purge data files for {full}: {pe}")

            self.catalog().drop_table(full)
            logger.info(f"Dropped Iceberg table: {full}")
            return {"ok": True, "table": full, "purged_paths": deleted_files}
        except Exception as e:
            logger.error(f"Error dropping table {full}: {e}")
            return {"ok": False, "error": str(e)}

    # ── Read / Write ──────────────────────────────────────────────────────────

    def read_table_to_arrow(self, namespace: str, table_name: str) -> Optional[pa.Table]:
        """Read entire Iceberg table into a PyArrow table (for downstream agents)."""
        try:
            tbl = self.catalog().load_table(f"{namespace}.{table_name}")
            return tbl.scan().to_arrow()
        except Exception as e:
            logger.error(f"Error reading {namespace}.{table_name}: {e}")
            return None

    def write_arrow_to_table(
        self,
        namespace: str,
        table_name: str,
        arrow_table: pa.Table,
        overwrite: bool = False,
    ) -> bool:
        """Write an Arrow table to Iceberg (create if not exists, else append/overwrite)."""
        full = f"{namespace}.{table_name}"
        logger.debug(f"Attempting to write {len(arrow_table)} rows to Iceberg table: {full}")
        try:
            cat = self.catalog()
            self.ensure_namespace(namespace)
            logger.debug(f"Namespace {namespace} ensured.")

            if self.table_exists(namespace, table_name):
                logger.debug(f"Table {full} already exists. Overwrite: {overwrite}")
                tbl = cat.load_table(full)
                if overwrite:
                    tbl.overwrite(arrow_table)
                    logger.info(f"Overwrote {len(arrow_table)} rows to {full}")
                else:
                    tbl.append(arrow_table)
                    logger.info(f"Appended {len(arrow_table)} rows to {full}")
            else:
                logger.debug(f"Table {full} does not exist. Creating new table.")
                cat.create_table(full, schema=arrow_table.schema)
                tbl = cat.load_table(full)
                tbl.overwrite(arrow_table)
                logger.info(f"Created and wrote {len(arrow_table)} rows to new table {full}")

            # Invalidate catalog cache so next read picks up new files
            self._catalog = None
            logger.info(f"Successfully wrote {len(arrow_table)} rows to {full}")
            return True

        except Exception as e:
            logger.error(f"Error writing to {namespace}.{table_name}: {e}", exc_info=True)
            return False

    # ── Health ────────────────────────────────────────────────────────────────

    def test_connection(self) -> dict[str, Any]:
        try:
            self.catalog()
            namespaces = self.list_namespaces()
            return {
                "status":    "connected",
                "catalog":   settings.iceberg_catalog,
                "warehouse": settings.iceberg_warehouse,
                "namespaces": namespaces,
            }
        except Exception as e:
            return {"status": "failed", "message": str(e)}


# ── Singleton ─────────────────────────────────────────────────────────────────

_iceberg_service: Optional[IcebergService] = None


def get_iceberg_service() -> IcebergService:
    global _iceberg_service
    if _iceberg_service is None:
        _iceberg_service = IcebergService()
    return _iceberg_service
