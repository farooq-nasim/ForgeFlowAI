"""File Ingest Service — reads semi/unstructured files into PyArrow tables.

Supported formats:
  - CSV / TSV
  - Parquet
  - JSON (records array or JSONL newline-delimited)
  - Avro  (via fastavro)
  - Excel (.xlsx / .xls)
  - Plain text / clinical notes (.txt)
  - Images (.png, .jpg, .jpeg, .tiff, .bmp) — OCR via Ollama vision or base64 description
"""
import base64
import io
import json
import logging
import mimetypes
import threading
from pathlib import Path
from typing import Any, Optional

import pyarrow as pa

logger = logging.getLogger(__name__)

# ── Supported extensions ───────────────────────────────────────────────────────

TABULAR_EXTS  = {".csv", ".tsv", ".txt"}
PARQUET_EXTS  = {".parquet", ".pq"}
JSON_EXTS     = {".json", ".jsonl", ".ndjson"}
AVRO_EXTS     = {".avro"}
EXCEL_EXTS    = {".xlsx", ".xls"}
IMAGE_EXTS    = {".png", ".jpg", ".jpeg", ".tiff", ".tif", ".bmp", ".gif", ".webp"}
ALL_SUPPORTED = TABULAR_EXTS | PARQUET_EXTS | JSON_EXTS | AVRO_EXTS | EXCEL_EXTS | IMAGE_EXTS


def detect_format(filename: str) -> str:
    """Return a human-readable format name from filename."""
    ext = Path(filename).suffix.lower()
    if ext in PARQUET_EXTS:  return "parquet"
    if ext in AVRO_EXTS:     return "avro"
    if ext in JSON_EXTS:     return "json"
    if ext in EXCEL_EXTS:    return "excel"
    if ext in IMAGE_EXTS:    return "image"
    if ext == ".tsv":        return "tsv"
    if ext == ".txt":        return "text"
    return "csv"


# ── Core reader ───────────────────────────────────────────────────────────────

class FileIngestService:
    """Reads any supported file format into a PyArrow Table."""

    # Native readers (PyArrow/FastAvro/etc.) can be unstable under concurrent access
    # on some macOS/runtime combinations. Serialize reads to avoid allocator crashes.
    _read_lock = threading.Lock()

    def read_file(
        self,
        file_path: str,
        *,
        sheet_name: Optional[str] = None,
        delimiter: Optional[str] = None,
        max_rows: Optional[int] = None,
        ollama_url: str = "http://localhost:11434",
        ollama_model: str = "qwen2.5-coder:7b",
        extract_text_with_llm: bool = False,
    ) -> dict[str, Any]:
        """
        Read a file and return:
          {
            "table": pa.Table,
            "format": str,
            "rows": int,
            "columns": list[str],
            "raw_text": str | None,   # for text / image files
            "preview": list[dict],    # first 5 rows as dicts
          }
        """
        with self._read_lock:
            path = Path(file_path)
            if not path.exists():
                raise FileNotFoundError(f"File not found: {file_path}")

            ext = path.suffix.lower()
            fmt = detect_format(path.name)

            # ── Parquet ──────────────────────────────────────────────────────────
            if ext in PARQUET_EXTS:
                table = self._read_parquet(file_path, max_rows)
                return self._result(table, "parquet")

            # ── Avro ─────────────────────────────────────────────────────────────
            if ext in AVRO_EXTS:
                table = self._read_avro(file_path, max_rows)
                return self._result(table, "avro")

            # ── JSON / JSONL ──────────────────────────────────────────────────────
            if ext in JSON_EXTS:
                table = self._read_json(file_path, max_rows)
                return self._result(table, "json")

            # ── Excel ─────────────────────────────────────────────────────────────
            if ext in EXCEL_EXTS:
                table = self._read_excel(file_path, sheet_name, max_rows)
                return self._result(table, "excel")

            # ── CSV / TSV ─────────────────────────────────────────────────────────
            if ext in TABULAR_EXTS and ext not in IMAGE_EXTS:
                # Plain text with many columns → CSV
                # Plain text with one column → treat as document
                table = self._read_csv(file_path, delimiter or ("\t" if ext == ".tsv" else ","), max_rows)
                if table.num_columns == 1 and table.num_rows > 0:
                    # Looks like a prose text file — treat as document
                    col_name = table.column_names[0]
                    raw_text = "\n".join(str(v.as_py()) for v in table.column(col_name))
                    if extract_text_with_llm:
                        structured = self._llm_extract(raw_text, ollama_url, ollama_model, path.name)
                        table = _dicts_to_arrow([structured])
                    else:
                        table = pa.table({
                            "filename":    pa.array([path.name]),
                            "raw_text":    pa.array([raw_text]),
                            "char_count":  pa.array([len(raw_text)]),
                        })
                    res = self._result(table, "text")
                    res["raw_text"] = raw_text
                    return res
                if max_rows:
                    table = table.slice(0, max_rows)
                return self._result(table, "csv")

            # ── Images ────────────────────────────────────────────────────────────
            if ext in IMAGE_EXTS:
                return self._read_image(file_path, ollama_url, ollama_model, extract_text_with_llm)

            raise ValueError(f"Unsupported file format: {ext}")

    # ── Format-specific readers ────────────────────────────────────────────────

    def _read_avro(self, file_path: str, max_rows: Optional[int]) -> pa.Table:
        try:
            import fastavro
        except ImportError:
            raise RuntimeError("fastavro not installed. Run: pip install fastavro")
        with open(file_path, "rb") as f:
            reader = fastavro.reader(f)
            records = []
            for i, record in enumerate(reader):
                if max_rows and i >= max_rows:
                    break
                records.append(record)
        return _dicts_to_arrow(records)

    def _read_parquet(self, file_path: str, max_rows: Optional[int]) -> pa.Table:
        """Read Parquet via DuckDB to avoid PyArrow filesystem crashes on some macOS setups."""
        try:
            import duckdb
            import pandas as pd
        except ImportError:
            raise RuntimeError("duckdb / pandas not installed. Run: pip install duckdb pandas")
        con = duckdb.connect()
        try:
            if max_rows:
                df = con.execute("SELECT * FROM read_parquet(?) LIMIT ?", [file_path, int(max_rows)]).fetchdf()
            else:
                df = con.execute("SELECT * FROM read_parquet(?)", [file_path]).fetchdf()
        finally:
            con.close()
        return pa.Table.from_pandas(df, preserve_index=False)

    def _read_json(self, file_path: str, max_rows: Optional[int]) -> pa.Table:
        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read().strip()

        # Try JSONL (newline-delimited JSON)
        if "\n" in content and content[0] != "[":
            records = []
            for line in content.splitlines():
                line = line.strip()
                if line:
                    try:
                        records.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
                    if max_rows and len(records) >= max_rows:
                        break
            return _dicts_to_arrow(records)

        # Standard JSON array or object
        data = json.loads(content)
        if isinstance(data, list):
            if max_rows:
                data = data[:max_rows]
            return _dicts_to_arrow(data)
        elif isinstance(data, dict):
            # Try common envelope keys
            for key in ("data", "records", "rows", "items", "results"):
                if key in data and isinstance(data[key], list):
                    rows = data[key][:max_rows] if max_rows else data[key]
                    return _dicts_to_arrow(rows)
            # Treat as single record
            return _dicts_to_arrow([data])
        raise ValueError("JSON file must contain an array or object with a records key")

    def _read_csv(self, file_path: str, delimiter: str, max_rows: Optional[int]) -> pa.Table:
        try:
            import pandas as pd
        except ImportError:
            raise RuntimeError("pandas not installed. Run: pip install pandas")
        na_values = ["", "NA", "N/A", "null", "NULL", "None", "none", "NaN"]
        true_values = ["true", "True", "TRUE", "yes", "Yes", "1"]
        false_values = ["false", "False", "FALSE", "no", "No", "0"]
        df = pd.read_csv(
            file_path,
            sep=delimiter,
            nrows=max_rows if max_rows else None,
            na_values=na_values,
            true_values=true_values,
            false_values=false_values,
            keep_default_na=True,
            low_memory=False,
        )
        return pa.Table.from_pandas(df, preserve_index=False)

    def _read_excel(self, file_path: str, sheet_name: Optional[str], max_rows: Optional[int]) -> pa.Table:
        try:
            import openpyxl
            import pandas as pd
        except ImportError:
            raise RuntimeError("openpyxl / pandas not installed. Run: pip install openpyxl pandas")
        df = pd.read_excel(file_path, sheet_name=sheet_name or 0, nrows=max_rows)
        return pa.Table.from_pandas(df, preserve_index=False)

    def _read_image(
        self,
        file_path: str,
        ollama_url: str,
        ollama_model: str,
        use_llm: bool,
    ) -> dict[str, Any]:
        """Read an image and optionally extract text/description via Ollama vision."""
        path = Path(file_path)
        with open(file_path, "rb") as f:
            img_bytes = f.read()
        b64 = base64.b64encode(img_bytes).decode()
        mime = mimetypes.guess_type(file_path)[0] or "image/png"
        file_size = len(img_bytes)

        raw_text: Optional[str] = None
        extracted: dict[str, Any] = {}

        if use_llm:
            # Try Ollama vision model
            raw_text = self._ollama_vision(b64, mime, ollama_url, ollama_model, path.name)
            if raw_text:
                extracted = self._llm_extract(raw_text, ollama_url, ollama_model, path.name)

        table = pa.table({
            "filename":          pa.array([path.name]),
            "file_size_bytes":   pa.array([file_size]),
            "mime_type":         pa.array([mime]),
            "raw_text":          pa.array([raw_text or ""]),
            **{k: pa.array([str(v)]) for k, v in extracted.items() if k not in ("filename",)},
        })

        res = self._result(table, "image")
        res["raw_text"] = raw_text
        return res

    # ── LLM helpers ───────────────────────────────────────────────────────────

    def _ollama_vision(self, b64: str, mime: str, url: str, model: str, filename: str) -> Optional[str]:
        """Call Ollama with an image and return the model's text description."""
        import requests
        try:
            resp = requests.post(
                f"{url}/api/generate",
                json={
                    "model": model,
                    "prompt": (
                        f"This is a medical/clinical document image named '{filename}'. "
                        "Please extract ALL text you can read from this image. "
                        "Return only the extracted text, preserving structure."
                    ),
                    "images": [b64],
                    "stream": False,
                },
                timeout=120,
            )
            resp.raise_for_status()
            return resp.json().get("response", "")
        except Exception as e:
            logger.warning(f"Ollama vision failed: {e}")
            return None

    def _llm_extract(self, text: str, url: str, model: str, filename: str) -> dict[str, Any]:
        """Use Ollama to extract structured fields from unstructured text."""
        import requests
        prompt = f"""Extract structured data from this clinical/medical document.
File: {filename}

TEXT:
{text[:3000]}

Return ONLY valid JSON with these fields (use null if not found):
{{
  "patient_id": null,
  "date": null,
  "diagnosis": null,
  "procedures": [],
  "medications": [],
  "provider": null,
  "notes": null,
  "document_type": null
}}"""
        try:
            resp = requests.post(
                f"{url}/api/generate",
                json={"model": model, "prompt": prompt, "stream": False, "format": "json"},
                timeout=60,
            )
            resp.raise_for_status()
            raw = resp.json()
            return raw
        except Exception as e:
            logger.warning(f"LLM extraction failed: {e}")
        return {}

    # ── Utility ───────────────────────────────────────────────────────────────

    def _result(self, table: pa.Table, fmt: str) -> dict[str, Any]:
        preview = []
        n = min(5, table.num_rows)
        for i in range(n):
            preview.append({col: table.column(col)[i].as_py() for col in table.column_names})
        return {
            "table":   table,
            "format":  fmt,
            "rows":    table.num_rows,
            "columns": table.column_names,
            "raw_text": None,
            "preview": preview,
        }

    def get_file_info(self, file_path: str) -> dict[str, Any]:
        """Return basic file metadata without reading content."""
        path = Path(file_path)
        stat = path.stat()
        return {
            "name":       path.name,
            "size_bytes": stat.st_size,
            "format":     detect_format(path.name),
            "extension":  path.suffix.lower(),
            "is_tabular": path.suffix.lower() in (TABULAR_EXTS | PARQUET_EXTS | JSON_EXTS | AVRO_EXTS | EXCEL_EXTS),
            "is_image":   path.suffix.lower() in IMAGE_EXTS,
        }


# ── Helper functions ──────────────────────────────────────────────────────────

def _dicts_to_arrow(records: list[dict]) -> pa.Table:
    """Convert a list of dicts to a PyArrow table, handling mixed/null types."""
    if not records:
        return pa.table({})
    # Collect all keys
    all_keys: list[str] = []
    seen: set[str] = set()
    for r in records:
        for k in r:
            if k not in seen:
                all_keys.append(k)
                seen.add(k)
    columns: dict[str, list] = {k: [] for k in all_keys}
    for r in records:
        for k in all_keys:
            val = r.get(k)
            # Flatten dicts/lists to JSON string
            if isinstance(val, (dict, list)):
                val = json.dumps(val, default=str)
            columns[k].append(val)
    arrays = {}
    for k, vals in columns.items():
        try:
            arrays[k] = pa.array(vals)
        except Exception:
            arrays[k] = pa.array([str(v) if v is not None else None for v in vals])
    return pa.table(arrays)


# ── Singleton ─────────────────────────────────────────────────────────────────

_file_service: Optional[FileIngestService] = None

def get_file_service() -> FileIngestService:
    global _file_service
    if _file_service is None:
        _file_service = FileIngestService()
    return _file_service
