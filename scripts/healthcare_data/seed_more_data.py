#!/usr/bin/env python3
"""Append additional synthetic healthcare data to an existing database."""

from __future__ import annotations

import argparse
import os
import sys
import time

try:
    import psycopg2
except ImportError as exc:  # pragma: no cover
    raise SystemExit(
        "Missing dependency: psycopg2-binary. Install with `pip install psycopg2-binary`."
    ) from exc


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Append additional synthetic rows.")
    parser.add_argument("--db-name", default=os.getenv("PGDATABASE", "healthcare_synthetic"))
    parser.add_argument("--db-user", default=os.getenv("PGUSER", "postgres"))
    parser.add_argument("--db-password", default=os.getenv("PGPASSWORD", "postgres"))
    parser.add_argument("--db-host", default=os.getenv("PGHOST", "localhost"))
    parser.add_argument("--db-port", type=int, default=int(os.getenv("PGPORT", "5432")))

    parser.add_argument("--patients", type=int, default=250_000)
    parser.add_argument("--doctors", type=int, default=20_000)
    parser.add_argument("--clinical", type=int, default=250_000)
    parser.add_argument("--operations", type=int, default=250_000)
    parser.add_argument("--notes", type=int, default=250_000)
    parser.add_argument("--labs", type=int, default=250_000)
    parser.add_argument("--radiology", type=int, default=250_000)
    parser.add_argument("--dirty-ratio", type=float, default=0.18)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not (0 <= args.dirty_ratio <= 1):
        raise SystemExit("--dirty-ratio must be between 0 and 1")

    conn = psycopg2.connect(
        dbname=args.db_name,
        user=args.db_user,
        password=args.db_password,
        host=args.db_host,
        port=args.db_port,
    )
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
                    args.patients,
                    args.doctors,
                    args.clinical,
                    args.operations,
                    args.notes,
                    args.labs,
                    args.radiology,
                    args.dirty_ratio,
                ),
            )
        conn.commit()
    finally:
        conn.close()

    elapsed = time.perf_counter() - start
    print(f"[done] inserted additional rows in {elapsed:.2f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
