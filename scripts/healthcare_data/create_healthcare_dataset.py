#!/usr/bin/env python3
"""Create a healthcare Postgres database, schema, and high-volume synthetic data."""

from __future__ import annotations

import argparse
import os
import pathlib
import sys
import time

try:
    import psycopg2
except ImportError as exc:  # pragma: no cover
    raise SystemExit(
        "Missing dependency: psycopg2-binary. Install with `pip install psycopg2-binary`."
    ) from exc


SCRIPT_DIR = pathlib.Path(__file__).resolve().parent
SCHEMA_SQL = SCRIPT_DIR / "schema.sql"


def _connect(dbname: str, user: str, password: str, host: str, port: int):
    return psycopg2.connect(
        dbname=dbname,
        user=user,
        password=password,
        host=host,
        port=port,
    )


def ensure_database(dbname: str, user: str, password: str, host: str, port: int) -> None:
    conn = _connect("postgres", user, password, host, port)
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (dbname,))
            exists = cur.fetchone() is not None
            if not exists:
                cur.execute(f'CREATE DATABASE "{dbname}"')
                print(f"[ok] created database: {dbname}")
            else:
                print(f"[ok] database already exists: {dbname}")
    finally:
        conn.close()


def apply_schema(dbname: str, user: str, password: str, host: str, port: int) -> None:
    sql_text = SCHEMA_SQL.read_text(encoding="utf-8")
    conn = _connect(dbname, user, password, host, port)
    conn.autocommit = False
    try:
        with conn.cursor() as cur:
            cur.execute(sql_text)
        conn.commit()
        print("[ok] schema applied")
    finally:
        conn.close()


def seed_data(
    dbname: str,
    user: str,
    password: str,
    host: str,
    port: int,
    patients: int,
    doctors: int,
    clinical: int,
    operations: int,
    notes: int,
    labs: int,
    radiology: int,
    dirty_ratio: float,
) -> None:
    conn = _connect(dbname, user, password, host, port)
    conn.autocommit = False
    start = time.perf_counter()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT healthcare.seed_healthcare_data(
                    %s, %s, %s, %s, %s, %s, %s, %s
                )
                """,
                (
                    patients,
                    doctors,
                    clinical,
                    operations,
                    notes,
                    labs,
                    radiology,
                    dirty_ratio,
                ),
            )
        conn.commit()
    finally:
        conn.close()
    elapsed = time.perf_counter() - start
    print(f"[ok] seeded data in {elapsed:.2f}s")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create healthcare DB schema and insert synthetic data at scale."
    )
    parser.add_argument("--db-name", default=os.getenv("PGDATABASE", "healthcare_synthetic"))
    parser.add_argument("--db-user", default=os.getenv("PGUSER", "postgres"))
    parser.add_argument("--db-password", default=os.getenv("PGPASSWORD", "postgres"))
    parser.add_argument("--db-host", default=os.getenv("PGHOST", "localhost"))
    parser.add_argument("--db-port", type=int, default=int(os.getenv("PGPORT", "5432")))

    parser.add_argument("--patients", type=int, default=1_000_000)
    parser.add_argument("--doctors", type=int, default=150_000)
    parser.add_argument("--clinical", type=int, default=1_000_000)
    parser.add_argument("--operations", type=int, default=1_000_000)
    parser.add_argument("--notes", type=int, default=1_000_000)
    parser.add_argument("--labs", type=int, default=1_000_000)
    parser.add_argument("--radiology", type=int, default=1_000_000)
    parser.add_argument(
        "--dirty-ratio",
        type=float,
        default=0.18,
        help="Fraction of dirty records per table. Use 0.15 to 0.20.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not (0.0 <= args.dirty_ratio <= 1.0):
        raise SystemExit("--dirty-ratio must be between 0 and 1")

    if not SCHEMA_SQL.exists():
        raise SystemExit(f"schema file not found: {SCHEMA_SQL}")

    ensure_database(args.db_name, args.db_user, args.db_password, args.db_host, args.db_port)
    apply_schema(args.db_name, args.db_user, args.db_password, args.db_host, args.db_port)
    seed_data(
        dbname=args.db_name,
        user=args.db_user,
        password=args.db_password,
        host=args.db_host,
        port=args.db_port,
        patients=args.patients,
        doctors=args.doctors,
        clinical=args.clinical,
        operations=args.operations,
        notes=args.notes,
        labs=args.labs,
        radiology=args.radiology,
        dirty_ratio=args.dirty_ratio,
    )
    print("[done] healthcare synthetic database is ready")
    return 0


if __name__ == "__main__":
    sys.exit(main())
