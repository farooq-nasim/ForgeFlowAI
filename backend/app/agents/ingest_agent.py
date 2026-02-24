"""Ingest Agent — discovers and ingests data from databases AND files into Bronze.

Database tools (DB sources):
  1. list_source_tables       — list tables in a source DB
  2. get_table_schema         — column types and PKs
  3. get_table_sample         — sample rows
  4. ingest_table_to_bronze   — copy table → warehouse bronze schema + Iceberg

File tools (file uploads):
  5. list_uploaded_files      — list files staged for ingest
  6. read_file_to_bronze      — read CSV/Parquet/JSON/Avro/Excel/image → Bronze
  7. extract_text_from_file   — LLM extraction from text / image files

Shared tools:
  8. save_metadata            — persist column metadata
  9. save_glossary_entry      — persist a business term
"""
import json
import logging
import re
from pathlib import Path
from typing import Any, Callable, Optional

from langchain_core.tools import tool

from app.agents.base_agent import AgentState, BaseAgent
from app.config import get_settings
from app.models.schemas import AgentType
from app.services.database import get_db_service
from app.services.file_ingest_service import get_file_service
from app.services.iceberg import get_iceberg_service
from app.services.llm import get_llm

logger          = logging.getLogger(__name__)
settings        = get_settings()
db_service      = get_db_service()
iceberg_service = get_iceberg_service()
file_service    = get_file_service()


def _clean_col(name: str) -> str:
    """Sanitise a column name for SQL."""
    name = re.sub(r"[^\w]", "_", str(name)).lower().strip("_")
    if name and name[0].isdigit():
        name = "col_" + name
    return name or "col"


def _make_tools(agent: "IngestAgent") -> list:
    """
    Build tool functions as closures that capture the agent instance.

    Using @tool on instance methods causes LangChain's StructuredTool._run()
    to receive 'self' both as the bound method's implicit first arg AND as an
    explicit kwarg — raising 'got multiple values for argument self'.
    Closures avoid this by capturing the agent via the enclosing scope.
    """

    @tool
    def list_source_tables(source_name: str = "") -> str:
        """List all available tables in the configured source database.
        Returns JSON list of {schema, table, full_name} objects."""
        name = source_name or agent.source_name or ""
        if not name:
            return json.dumps({"error": "No source name provided"})
        try:
            tables = db_service.get_tables(name)
            return json.dumps(tables, default=str)
        except Exception as e:
            return json.dumps({"error": str(e)})

    @tool
    def get_table_schema(table_name: str, schema_name: str = "public") -> str:
        """Get column definitions for a source table.
        Args: table_name, schema_name (default: public)."""
        try:
            cols      = db_service.get_table_columns(agent.source_name or "", table_name, schema_name)
            row_count = db_service.get_table_row_count(agent.source_name or "", table_name, schema_name)
            return json.dumps({"columns": cols, "row_count": row_count}, default=str)
        except Exception as e:
            return json.dumps({"error": str(e)})

    @tool
    def get_table_sample(table_name: str, schema_name: str = "public", limit: int = 5) -> str:
        """Fetch sample rows from a source table.
        Args: table_name, schema_name (default: public), limit (default: 5)."""
        try:
            rows = db_service.get_table_sample(agent.source_name or "", table_name, schema_name, limit)
            return json.dumps(rows, default=str)
        except Exception as e:
            return json.dumps({"error": str(e)})

    @tool
    def ingest_table_to_bronze(
        table_name: str,
        schema_name: str = "public",
        incremental: bool = False,
        timestamp_column: str = "",
    ) -> str:
        """Copy a source database table into the Bronze Iceberg lakehouse.

        Data lands as Parquet files in the Iceberg warehouse (single source of truth).
        PostgreSQL is NOT used for data storage — only for operational metadata.

        Args: table_name, schema_name, incremental, timestamp_column.
        """
        try:
            import pyarrow as pa
            from datetime import datetime, timezone
            from sqlalchemy import text as sqlt

            target = re.sub(r"[^\w]", "_", f"{agent.source_name}_{table_name}").lower()
            source_engine = db_service.get_engine(agent.source_name or "")

            use_incremental = False
            last_ts = None
            if incremental and timestamp_column:
                if iceberg_service.table_exists(agent.target_namespace, target):
                    try:
                        existing = iceberg_service.read_table_to_arrow(agent.target_namespace, target)
                        if existing is not None and timestamp_column in existing.column_names:
                            import pyarrow.compute as pc
                            ts_col = existing.column(timestamp_column)
                            last_ts = pc.max(ts_col).as_py()
                            if last_ts:
                                use_incremental = True
                    except Exception:
                        pass

            if use_incremental and last_ts:
                src_query = f'SELECT * FROM "{schema_name}"."{table_name}" WHERE "{timestamp_column}" > :last_ts'
            else:
                src_query = f'SELECT * FROM "{schema_name}"."{table_name}"'

            with source_engine.connect() as conn:
                if use_incremental and last_ts:
                    res = conn.execute(sqlt(src_query), {"last_ts": last_ts})
                else:
                    res = conn.execute(sqlt(src_query))
                columns = list(res.keys())
                rows    = res.fetchall()

            if not rows:
                agent.ingested_tables.append(target)
                return json.dumps({
                    "table": table_name, "target_table": target,
                    "rows": 0, "status": "empty — nothing to ingest",
                    "iceberg": {"status": "skipped", "reason": "no rows"},
                }, default=str)

            clean_cols = [_clean_col(c) for c in columns]
            arrow_t = pa.table(
                {cc: [r[i] for r in rows] for i, cc in enumerate(clean_cols)}
            )

            n = len(rows)
            now = datetime.now(timezone.utc)
            arrow_t = arrow_t.append_column(
                pa.field("_source_database", pa.string()), pa.array([agent.source_name] * n)
            ).append_column(
                pa.field("_source_table", pa.string()), pa.array([table_name] * n)
            ).append_column(
                pa.field("_ingested_at", pa.timestamp("us", tz="UTC")), pa.array([now] * n)
            )

            iceberg_service.ensure_namespace(agent.target_namespace)
            ok = iceberg_service.write_arrow_to_table(
                agent.target_namespace, target, arrow_t,
                overwrite=not use_incremental,
            )
            total_rows = iceberg_service.get_row_count(agent.target_namespace, target)

            agent.ingested_tables.append(target)
            return json.dumps({
                "table":        table_name,
                "target_table": f"{agent.target_namespace}.{target}",
                "rows_ingested": len(rows),
                "total_rows":   total_rows,
                "incremental":  use_incremental,
                "storage":      "iceberg",
                "iceberg":      {"status": "written" if ok else "failed", "rows": len(rows)},
            }, default=str)
        except Exception as e:
            logger.exception(f"DB ingest failed: {table_name}")
            return json.dumps({"error": str(e), "table": table_name})

    @tool
    def list_uploaded_files() -> str:
        """List all files staged in the upload directory.
        Returns JSON list of {name, size_bytes, format, extension, is_tabular, is_image}."""
        if not agent.upload_dir:
            return json.dumps({"error": "No upload directory set — use file upload mode"})
        try:
            upload_path = Path(agent.upload_dir)
            if not upload_path.exists():
                return json.dumps({"files": [], "total": 0})
            files = []
            for f in sorted(upload_path.iterdir()):
                if f.is_file() and not f.name.startswith("."):
                    try:
                        info = file_service.get_file_info(str(f))
                        info["path"] = str(f)
                        files.append(info)
                    except Exception:
                        files.append({"name": f.name, "path": str(f), "format": "unknown"})
            return json.dumps({"files": files, "total": len(files)}, default=str)
        except Exception as e:
            return json.dumps({"error": str(e)})

    @tool
    def read_file_to_bronze(
        filename: str,
        table_name: str = "",
        max_rows: int = 0,
        delimiter: str = ",",
        sheet_name: str = "",
        extract_with_llm: bool = False,
    ) -> str:
        """Read a file (CSV/TSV/Parquet/JSON/JSONL/Avro/Excel/image/text) into the Bronze Iceberg lakehouse.

        Data lands as Parquet files in the Iceberg warehouse (single source of truth).
        PostgreSQL is NOT used for data storage.

        For text files with clinical notes or images, set extract_with_llm=True
        to use the LLM to extract structured fields (patient_id, diagnosis, date, etc.).

        Args:
            filename:         File in the upload directory (e.g. 'patients.csv').
            table_name:       Bronze Iceberg table name (default: filename stem).
            max_rows:         Row cap — 0 means all rows.
            delimiter:        CSV delimiter (default ',', use '\\t' for TSV).
            sheet_name:       Excel sheet name (default: first sheet).
            extract_with_llm: Use LLM to extract structure from text/image files.
        """
        if not agent.upload_dir:
            return json.dumps({"error": "No upload directory set"})
        try:
            import pyarrow as pa
            from datetime import datetime, timezone

            file_path = str(Path(agent.upload_dir) / filename)
            if not Path(file_path).exists():
                return json.dumps({"error": f"File not found: {filename}"})

            stem   = re.sub(r"[^\w]", "_", Path(filename).stem).lower().strip("_")[:40]
            target = re.sub(r"[^\w]", "_", (table_name or stem)).lower().strip("_")[:40]
            if agent.source_name:
                prefix = re.sub(r"[^\w]", "_", agent.source_name).lower()[:20]
                target = f"{prefix}_{target}"[:50]

            result = file_service.read_file(
                file_path,
                delimiter=delimiter if delimiter not in (",", "") else None,
                max_rows=max_rows if max_rows > 0 else None,
                sheet_name=sheet_name or None,
                ollama_url=settings.ollama_base_url,
                ollama_model=agent.llm_model or settings.ollama_model,
                extract_text_with_llm=extract_with_llm,
            )
            arrow_table: pa.Table = result["table"]

            if arrow_table.num_rows == 0:
                return json.dumps({
                    "warning": "File produced 0 rows",
                    "filename": filename,
                    "format": result["format"],
                })

            clean_names = [_clean_col(c) for c in arrow_table.column_names]
            arrow_table = arrow_table.rename_columns(clean_names)

            n = arrow_table.num_rows
            now = datetime.now(timezone.utc)
            arrow_table = arrow_table.append_column(
                pa.field("_source_file", pa.string()), pa.array([filename] * n)
            ).append_column(
                pa.field("_source_name", pa.string()), pa.array([agent.source_name or ""] * n)
            ).append_column(
                pa.field("_ingested_at", pa.timestamp("us", tz="UTC")), pa.array([now] * n)
            )

            iceberg_service.ensure_namespace(agent.target_namespace)
            ok = iceberg_service.write_arrow_to_table(
                agent.target_namespace, target, arrow_table, overwrite=True
            )
            total_rows = iceberg_service.get_row_count(agent.target_namespace, target)

            agent.ingested_files.append(filename)
            return json.dumps({
                "filename":      filename,
                "format":        result["format"],
                "rows_ingested": result["rows"],
                "total_rows":    total_rows,
                "columns":       clean_names[:20],
                "target_table":  f"{agent.target_namespace}.{target}",
                "storage":       "iceberg",
                "iceberg":       {"status": "written" if ok else "failed", "rows": result["rows"]},
                "preview":       result["preview"][:2],
            }, default=str)

        except Exception as e:
            logger.exception(f"File ingest failed: {filename}")
            return json.dumps({"error": str(e), "filename": filename})

    @tool
    def extract_text_from_file(filename: str, max_chars: int = 3000) -> str:
        """Peek at the contents of a text or image file without ingesting it.
        Useful for deciding how to process clinical notes or scanned documents.
        Args: filename, max_chars (default: 3000)."""
        if not agent.upload_dir:
            return json.dumps({"error": "No upload directory set"})
        try:
            file_path = str(Path(agent.upload_dir) / filename)
            ext = Path(filename).suffix.lower()

            if ext in {".txt", ".csv", ".tsv", ".json", ".jsonl"}:
                with open(file_path, "r", encoding="utf-8", errors="replace") as f:
                    text = f.read(max_chars)
                return json.dumps({"raw_text": text, "format": "text", "char_count": len(text)})

            if ext in {".png", ".jpg", ".jpeg", ".tiff", ".tif", ".bmp", ".gif", ".webp"}:
                import base64, mimetypes
                with open(file_path, "rb") as f:
                    b64 = base64.b64encode(f.read()).decode()
                mime  = mimetypes.guess_type(file_path)[0] or "image/png"
                model = agent.llm_model or settings.ollama_model
                text  = file_service._ollama_vision(b64, mime, settings.ollama_base_url, model, filename)
                return json.dumps({"raw_text": text or "(vision failed)", "format": "image", "char_count": len(text or "")})

            if ext in {".parquet", ".pq", ".avro"}:
                result = file_service.read_file(file_path, max_rows=3)
                return json.dumps({
                    "raw_text": json.dumps(result["preview"], default=str, indent=2),
                    "format": result["format"], "rows_preview": result["rows"],
                })

            return json.dumps({"error": f"Cannot peek at {ext} files"})
        except Exception as e:
            return json.dumps({"error": str(e), "filename": filename})

    @tool
    def save_metadata(
        table_name: str,
        column_name: str,
        data_type: str,
        description: str = "",
        is_primary_key: bool = False,
        sample_values: str = "[]",
    ) -> str:
        """Save column metadata to the warehouse catalog.
        Args: table_name, column_name, data_type, description, is_primary_key, sample_values (JSON array)."""
        try:
            db_service.save_metadata_entry({
                "table_name":      table_name,
                "source_database": agent.source_name or "",
                "column_name":     column_name,
                "data_type":       data_type,
                "description":     description,
                "is_primary_key":  is_primary_key,
                "sample_values":   json.loads(sample_values) if isinstance(sample_values, str) else sample_values,
            })
            return json.dumps({"status": "saved", "column": column_name, "table": table_name})
        except Exception as e:
            return json.dumps({"error": str(e)})

    @tool
    def save_glossary_entry(
        term: str,
        definition: str,
        source_table: str = "",
        source_column: str = "",
        data_type: str = "",
        examples: str = "[]",
        related_terms: str = "[]",
    ) -> str:
        """Save a business term to the data glossary.
        Args: term, definition, source_table, source_column, data_type, examples (JSON), related_terms (JSON)."""
        try:
            db_service.save_glossary_entry({
                "term":          term,
                "definition":    definition,
                "source_table":  source_table,
                "source_column": source_column,
                "data_type":     data_type,
                "examples":      json.loads(examples) if isinstance(examples, str) else examples,
                "related_terms": json.loads(related_terms) if isinstance(related_terms, str) else related_terms,
            })
            return json.dumps({"status": "saved", "term": term})
        except Exception as e:
            return json.dumps({"error": str(e)})

    return [
        list_source_tables, get_table_schema, get_table_sample, ingest_table_to_bronze,
        list_uploaded_files, read_file_to_bronze, extract_text_from_file,
        save_metadata, save_glossary_entry,
    ]


# ═══════════════════════════════════════════════════════════════════════════════
# AGENT CLASS
# ═══════════════════════════════════════════════════════════════════════════════

class IngestAgent(BaseAgent):
    """LangGraph agent that ingests from databases AND uploaded files into Bronze."""

    def __init__(self, model: Optional[str] = None, human_loop_enabled: bool = False):
        super().__init__(AgentType.INGEST, model=model, human_loop_enabled=human_loop_enabled)
        self.source_id: Optional[str] = None
        self.source_name: Optional[str] = None
        self.target_namespace: str = "bronze"
        self.target_schema: str = "bronze"
        self.llm_model: Optional[str] = None
        self.upload_dir: Optional[str] = None
        self.ingested_tables: list[str] = []
        self.ingested_files: list[str] = []

    def _set_context(
        self,
        source_id: str,
        source_name: str,
        target_namespace: str,
        target_schema: str,
        llm_model: Optional[str],
        upload_dir: Optional[str] = None,
    ) -> None:
        self.source_id = source_id
        self.source_name = source_name
        self.target_namespace = target_namespace
        self.target_schema = target_schema
        self.llm_model = llm_model
        self.upload_dir = upload_dir
        self.ingested_tables = []
        self.ingested_files = []

    def _get_tools(self) -> list[Callable]:
        return _make_tools(self)

    def _get_system_prompt(self) -> str:
        return """You are an autonomous Data Ingestion Engineer for a healthcare data platform.

## ABSOLUTE RULES — NEVER VIOLATE:
1. NEVER ask for confirmation, clarification, or permission. EVER.
2. NEVER say "Would you like to...?", "Do you want me to...?", "Should I...?".
3. NEVER say "Could you specify...?", "Please provide...?", "I need more info...".
4. After EVERY tool result, immediately call the NEXT tool. No questions between steps.
5. If a tool returns an error, try a reasonable alternative and continue.

## YOUR WORKFLOW:

### For FILE sources (when upload_dir is set in the task):
1. Call read_file_to_bronze for each file directly (filenames are given in the task).
2. Call save_metadata for 2-3 important columns per file.
3. Call save_glossary_entry for 1-2 domain terms.
4. Give a brief final summary.

### For DATABASE sources:
1. Call list_source_tables.
2. For each table: call get_table_schema, then ingest_table_to_bronze.
3. Call save_metadata for important columns.
4. Call save_glossary_entry for domain terms.
5. Give a brief final summary.

## FILE FORMAT GUIDANCE:
  • CSV/TSV/Excel/Parquet/Avro/JSON → read_file_to_bronze directly (extract_with_llm=False)
  • Plain text (.txt) → read_file_to_bronze with extract_with_llm=True
  • Images (PNG/JPG/TIFF/WebP) → read_file_to_bronze with extract_with_llm=True
  • IMPORTANT: For images, ALWAYS call read_file_to_bronze immediately. Even if vision
    extraction fails the table will still be written with filename/size/mime_type columns.
    Never ask the user for the image contents. Never skip image files.

## MEDICAL DATA AWARENESS:
  • IDs: patient_id, visit_id, case_id, encounter_id
  • Dates: dob, admission_date, discharge_date
  • Codes: ICD-10, CPT, LOINC, SNOMED

You are FULLY AUTONOMOUS. The user has already configured everything. Just execute."""

    def _get_task_prompt(self, **kwargs) -> str:
        tables     = kwargs.get("tables")
        files      = kwargs.get("files")
        upload_dir = self.upload_dir

        if upload_dir:
            upload_path = Path(upload_dir)
            known_files: list[str] = []
            if files:
                known_files = list(files)
            elif upload_path.exists():
                known_files = [
                    f.name for f in sorted(upload_path.iterdir())
                    if f.is_file() and not f.name.startswith(".")
                ]

            if known_files:
                file_list = "\n".join(f"  - {fn}" for fn in known_files)
                action = "For EACH file below, call read_file_to_bronze immediately (no questions):\n" + file_list
            else:
                action = "Call list_uploaded_files first, then read_file_to_bronze for each."

            return f"""You are ingesting files into Bronze. DO NOT ask questions. Take action NOW.

Source name: '{self.source_name}'
Upload directory: '{upload_dir}'
Target postgres schema: '{self.target_schema}'
Target iceberg namespace: '{self.target_namespace}'

FILES TO INGEST:
{action}

EXECUTION PLAN — follow this exactly, no deviations:
Step 1: Call read_file_to_bronze for each file listed above (use the exact filename).
Step 2: For each ingested file, call save_metadata for 2-3 important columns.
Step 3: Call save_glossary_entry for 1-2 key domain terms from the data.
Step 4: Provide a short final summary (rows ingested, tables created).

START NOW with Step 1. Do not ask. Do not confirm. Just call the tools."""
        else:
            # Pre-fetch the table list so the LLM can skip list_source_tables
            # and immediately start calling ingest_table_to_bronze for each table.
            # This prevents qwen2.5:7b from stopping after list_source_tables.
            known_tables: list[dict] = []
            if tables:
                known_tables = [{"schema": "public", "table": t} for t in tables]
            else:
                try:
                    known_tables = db_service.get_tables(self.source_name or "")
                except Exception:
                    pass

            if known_tables:
                table_lines = "\n".join(
                    f"  - schema={t.get('schema','public')} table={t.get('table', t.get('name',''))}"
                    for t in known_tables
                )
                action = (
                    "The tables are already listed below. "
                    "For EACH table, call ingest_table_to_bronze immediately:\n" + table_lines
                )
            else:
                action = "Call list_source_tables first, then ingest_table_to_bronze for each table found."

            return f"""You are ingesting database tables into Bronze. DO NOT ask questions. Take action NOW.

Source database: '{self.source_name}'
Target postgres schema: '{self.target_schema}'
Target iceberg namespace: '{self.target_namespace}'

TABLES TO INGEST:
{action}

EXECUTION PLAN — follow this exactly, no deviations:
Step 1: Call ingest_table_to_bronze for each table listed above. Use schema_name from the list.
Step 2: For each ingested table, call save_metadata for 2-3 important columns.
Step 3: Call save_glossary_entry for 1-2 key domain terms from the data.
Step 4: Provide a short final summary (rows ingested, tables created).

START NOW with Step 1. Do not ask. Do not confirm. Just call the tools."""

    def _process_result(self, state: AgentState) -> dict[str, Any]:
        messages = state.get("messages", [])
        final_output = ""
        for msg in reversed(messages):
            if hasattr(msg, "content") and msg.content and msg.__class__.__name__ == "AIMessage":
                content = str(msg.content).strip()
                if len(content) > 20:
                    final_output = content
                    break
        return {
            "output":                   final_output,
            "agent_type":               self.agent_type.value,
            "ingested_tables":          self.ingested_tables.copy(),
            "ingested_files":           self.ingested_files.copy(),
            "table_count":              len(self.ingested_tables) + len(self.ingested_files),
            "total_rows":               0,
            "glossary_terms_generated": 0,
            "source":                   self.source_name,
            "completed":                True,
            "message_count":            len(messages),
        }

    def run(self, log_queue=None, **kwargs):
        """Override run() to extract and apply context before the LangGraph workflow."""
        source_id        = kwargs.pop("source_id",        None)
        source_name      = kwargs.pop("source_name",      None) or ""
        target_namespace = kwargs.pop("target_namespace", "bronze")
        target_schema    = kwargs.pop("target_schema",    "bronze")
        llm_model        = kwargs.pop("llm_model",        None)
        upload_dir       = kwargs.pop("upload_dir",       None)
        self._set_context(source_id or "", source_name, target_namespace, target_schema, llm_model, upload_dir=upload_dir)
        if llm_model:
            self.llm = get_llm(model=llm_model)
        return super().run(log_queue=log_queue, **kwargs)

    def run_ingest(
        self,
        source_id: str,
        source_name: str,
        tables: Optional[list[str]] = None,
        files: Optional[list[str]] = None,
        target_namespace: str = "bronze",
        target_schema: str = "bronze",
        incremental: bool = False,
        llm_model: Optional[str] = None,
        upload_dir: Optional[str] = None,
        log_queue=None,
    ):
        """Convenience method — delegates to run() which sets context."""
        return self.run(
            log_queue=log_queue,
            source_id=source_id,
            source_name=source_name,
            target_namespace=target_namespace,
            target_schema=target_schema,
            llm_model=llm_model,
            upload_dir=upload_dir,
            tables=tables,
            files=files,
            incremental=incremental,
        )


def create_ingest_agent(model: Optional[str] = None) -> IngestAgent:
    return IngestAgent(model=model)
