"""Shared source semantics for ingest + quality profile routing."""
import hashlib
import re


_SOURCE_ALIASES = {
    "postgres": "postgresql",
    "postgresql": "postgresql",
    "mysql": "mysql",
    "mariadb": "mysql",
    "sqlite": "sqlite",
    "csv": "csv",
    "tsv": "csv",
    "parquet": "csv",
    "pq": "csv",
    "avro": "csv",
    "excel": "csv",
    "xlsx": "csv",
    "xls": "csv",
    "json": "json",
    "jsonl": "json",
    "ndjson": "json",
    "txt": "text",
    "text": "text",
    "image": "text",
    "rest_api": "rest_api",
    "api": "rest_api",
}


def canonical_source_type(source_type: str) -> str:
    raw = (source_type or "").strip().lower()
    if not raw:
        return "csv"
    return _SOURCE_ALIASES.get(raw, raw)


def _slug(value: str, max_len: int = 36) -> str:
    return re.sub(r"[^\w]", "_", value).lower().strip("_")[:max_len] or "unknown"


def bronze_table_name(source_type: str, source_name: str, dataset_name: str, max_len: int = 120) -> str:
    """
    Deterministic, collision-safe bronze table naming.
    Format: <source_type>__<source>__<dataset>__<hash8>
    """
    st = _slug(canonical_source_type(source_type), 20)
    src = _slug(source_name, 28)
    ds = _slug(dataset_name, 36)
    base = f"{st}__{src}__{ds}"
    digest = hashlib.sha1(f"{source_type}|{source_name}|{dataset_name}".encode("utf-8")).hexdigest()[:8]
    name = f"{base}__{digest}"
    return name[:max_len]
