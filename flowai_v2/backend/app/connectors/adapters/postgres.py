from __future__ import annotations

from typing import Any
from urllib.parse import quote_plus

from sqlalchemy import create_engine, inspect, text

from app.connectors.base import Connector, ExtractedObject


class PostgresConnector(Connector):
    def can_handle(self, source_type: str) -> bool:
        return source_type in {"postgres", "postgresql"}

    def extract(self, config: dict[str, Any], objects: list[str] | None = None) -> list[ExtractedObject]:
        url = _resolve_postgres_url(config)
        if not url:
            raise ValueError(
                "postgres connector requires config.url or config fields: host, database, username, password"
            )

        engine = create_engine(url, pool_pre_ping=True)
        inspector = inspect(engine)
        schema = config.get("schema", "public")
        table_names = objects or inspector.get_table_names(schema=schema)
        output: list[ExtractedObject] = []

        with engine.connect() as conn:
            for table_name in table_names:
                cols = inspector.get_columns(table_name, schema=schema)
                schema_map = {c["name"]: str(c["type"]) for c in cols}
                rows = conn.execute(text(f'SELECT * FROM "{schema}"."{table_name}" LIMIT 50000')).mappings().all()
                row_dicts = [dict(r) for r in rows]
                output.append(
                    ExtractedObject(
                        name=f"{schema}.{table_name}",
                        kind="table",
                        schema=schema_map,
                        rows=row_dicts,
                        blob_refs=[],
                        metadata={"source": "postgres", "schema": schema, "table": table_name},
                        preview=row_dicts[:5],
                    )
                )
        return output


def _resolve_postgres_url(config: dict[str, Any]) -> str | None:
    """Accept either config.url or host/port/database/username/password fields."""
    url = config.get("url")
    if isinstance(url, str) and url.strip():
        return url.strip()

    host = str(config.get("host") or "").strip()
    database = str(config.get("database") or "").strip()
    username = str(config.get("username") or "").strip()
    password = str(config.get("password") or "").strip()
    port = config.get("port", 5432)

    if not (host and database and username):
        return None

    pw = quote_plus(password) if password else ""
    if pw:
        return f"postgresql://{username}:{pw}@{host}:{port}/{database}"
    return f"postgresql://{username}@{host}:{port}/{database}"
