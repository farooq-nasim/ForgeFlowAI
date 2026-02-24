#!/usr/bin/env python3
"""Generate synthetic lab/radiology files on disk and link them in Postgres."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import os
import pathlib
import random
import struct
import sys
import zlib

try:
    import psycopg2
    from psycopg2.extras import execute_values
except ImportError as exc:  # pragma: no cover
    raise SystemExit(
        "Missing dependency: psycopg2-binary. Install with `pip install psycopg2-binary`."
    ) from exc


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    return (
        struct.pack("!I", len(data))
        + chunk_type
        + data
        + struct.pack("!I", zlib.crc32(chunk_type + data) & 0xFFFFFFFF)
    )


def write_grayscale_png(path: pathlib.Path, width: int, height: int, seed: int) -> None:
    rng = random.Random(seed)
    rows = []
    for y in range(height):
        row = bytearray()
        row.append(0)
        for x in range(width):
            base = int((x / max(width - 1, 1)) * 120 + (y / max(height - 1, 1)) * 100)
            noise = rng.randint(-30, 30)
            val = max(0, min(255, base + noise))
            row.append(val)
        rows.append(bytes(row))
    raw = b"".join(rows)
    compressed = zlib.compress(raw, 9)

    ihdr = struct.pack("!IIBBBBB", width, height, 8, 0, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", compressed) + _png_chunk(b"IEND", b"")
    path.write_bytes(png)


def _escape_pdf_text(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def write_simple_pdf(path: pathlib.Path, lines: list[str]) -> None:
    y = 780
    text_ops = ["BT", "/F1 11 Tf", "50 780 Td"]
    first = True
    for line in lines:
        safe = _escape_pdf_text(line[:180])
        if not first:
            text_ops.append("0 -16 Td")
        text_ops.append(f"({safe}) Tj")
        first = False
        y -= 16
        if y < 60:
            break
    text_ops.append("ET")
    stream = "\n".join(text_ops).encode("latin-1", errors="replace")

    objs = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >> endobj\n",
        b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
        b"5 0 obj << /Length " + str(len(stream)).encode("ascii") + b" >> stream\n" + stream + b"\nendstream endobj\n",
    ]

    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objs:
        offsets.append(len(pdf))
        pdf.extend(obj)
    xref_pos = len(pdf)
    pdf.extend(f"xref\n0 {len(offsets)}\n".encode("ascii"))
    pdf.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        pdf.extend(f"{off:010} 00000 n \n".encode("ascii"))
    pdf.extend(
        f"trailer << /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    path.write_bytes(pdf)


def sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate lab/radiology files and write file paths into Postgres."
    )
    parser.add_argument("--db-name", default=os.getenv("PGDATABASE", "healthcare_synthetic"))
    parser.add_argument("--db-user", default=os.getenv("PGUSER", "postgres"))
    parser.add_argument("--db-password", default=os.getenv("PGPASSWORD", "postgres"))
    parser.add_argument("--db-host", default=os.getenv("PGHOST", "localhost"))
    parser.add_argument("--db-port", type=int, default=int(os.getenv("PGPORT", "5432")))

    parser.add_argument(
        "--output-dir",
        default="./generated_medical_files",
        help="Directory where PDFs and scan images will be written.",
    )
    parser.add_argument("--lab-files", type=int, default=50_000)
    parser.add_argument("--radiology-files", type=int, default=50_000)
    parser.add_argument("--batch-size", type=int, default=1_000)
    parser.add_argument("--seed", type=int, default=42)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    rng = random.Random(args.seed)

    output_dir = pathlib.Path(args.output_dir).resolve()
    labs_dir = output_dir / "labs"
    rad_dir = output_dir / "radiology"
    labs_dir.mkdir(parents=True, exist_ok=True)
    rad_dir.mkdir(parents=True, exist_ok=True)

    conn = psycopg2.connect(
        dbname=args.db_name,
        user=args.db_user,
        password=args.db_password,
        host=args.db_host,
        port=args.db_port,
    )
    conn.autocommit = False

    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT lab_result_id, patient_id, analyte, result_value, unit, collected_at, is_dirty
                FROM healthcare.laboratory_results
                WHERE report_file_path IS NULL
                ORDER BY lab_result_id
                LIMIT %s
                """,
                (args.lab_files,),
            )
            lab_rows = cur.fetchall()

        lab_updates = []
        lab_assets = []
        for lab_result_id, patient_id, analyte, result_value, unit, collected_at, is_dirty in lab_rows:
            patient_dir = labs_dir / f"patient_{patient_id}"
            patient_dir.mkdir(parents=True, exist_ok=True)
            ext = "pdf" if rng.random() < 0.65 else "png"
            file_path = patient_dir / f"lab_{lab_result_id}.{ext}"

            ts = collected_at.isoformat() if isinstance(collected_at, dt.datetime) else str(collected_at)
            if ext == "pdf":
                write_simple_pdf(
                    file_path,
                    [
                        f"Synthetic Lab Report #{lab_result_id}",
                        f"Patient ID: {patient_id}",
                        f"Collected At: {ts}",
                        f"Analyte: {analyte}",
                        f"Value: {result_value} {unit}",
                        "Use for OCR / structured extraction testing.",
                    ],
                )
                mime = "application/pdf"
                kind = "lab_pdf"
            else:
                write_grayscale_png(file_path, width=640, height=480, seed=lab_result_id)
                mime = "image/png"
                kind = "lab_scan_image"

            size = file_path.stat().st_size
            checksum = sha256_file(file_path)
            lab_updates.append((str(file_path), lab_result_id))
            lab_assets.append(
                (
                    patient_id,
                    "laboratory_results",
                    lab_result_id,
                    kind,
                    mime,
                    str(file_path),
                    size,
                    checksum,
                    is_dirty,
                )
            )

        with conn.cursor() as cur:
            if lab_updates:
                execute_values(
                    cur,
                    """
                    UPDATE healthcare.laboratory_results AS t
                    SET report_file_path = v.report_file_path
                    FROM (VALUES %s) AS v(report_file_path, lab_result_id)
                    WHERE t.lab_result_id = v.lab_result_id
                    """,
                    lab_updates,
                    page_size=args.batch_size,
                )
                execute_values(
                    cur,
                    """
                    INSERT INTO healthcare.file_assets (
                        patient_id, source_table, source_id, file_kind, mime_type,
                        file_path, file_size_bytes, checksum_sha256, is_dirty
                    ) VALUES %s
                    """,
                    lab_assets,
                    page_size=args.batch_size,
                )

        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT radiology_result_id, patient_id, study_type, modality, captured_at, is_dirty
                FROM healthcare.radiology_results
                WHERE image_file_path IS NULL
                ORDER BY radiology_result_id
                LIMIT %s
                """,
                (args.radiology_files,),
            )
            rad_rows = cur.fetchall()

        rad_updates = []
        rad_assets = []
        for radiology_result_id, patient_id, study_type, modality, captured_at, is_dirty in rad_rows:
            patient_dir = rad_dir / f"patient_{patient_id}"
            patient_dir.mkdir(parents=True, exist_ok=True)

            image_path = patient_dir / f"radiology_{radiology_result_id}.png"
            report_path = patient_dir / f"radiology_{radiology_result_id}.pdf"
            write_grayscale_png(image_path, width=1024, height=1024, seed=radiology_result_id * 23)

            ts = captured_at.isoformat() if isinstance(captured_at, dt.datetime) else str(captured_at)
            write_simple_pdf(
                report_path,
                [
                    f"Synthetic Radiology Report #{radiology_result_id}",
                    f"Patient ID: {patient_id}",
                    f"Captured At: {ts}",
                    f"Modality: {modality}",
                    f"Study: {study_type}",
                    "Use for report extraction and model test pipelines.",
                ],
            )

            image_size = image_path.stat().st_size
            image_checksum = sha256_file(image_path)
            report_size = report_path.stat().st_size
            report_checksum = sha256_file(report_path)

            rad_updates.append((str(report_path), str(image_path), radiology_result_id))
            rad_assets.append(
                (
                    patient_id,
                    "radiology_results",
                    radiology_result_id,
                    "radiology_scan_image",
                    "image/png",
                    str(image_path),
                    image_size,
                    image_checksum,
                    is_dirty,
                )
            )
            rad_assets.append(
                (
                    patient_id,
                    "radiology_results",
                    radiology_result_id,
                    "radiology_pdf_report",
                    "application/pdf",
                    str(report_path),
                    report_size,
                    report_checksum,
                    is_dirty,
                )
            )

        with conn.cursor() as cur:
            if rad_updates:
                execute_values(
                    cur,
                    """
                    UPDATE healthcare.radiology_results AS t
                    SET report_file_path = v.report_file_path,
                        image_file_path = v.image_file_path
                    FROM (VALUES %s) AS v(report_file_path, image_file_path, radiology_result_id)
                    WHERE t.radiology_result_id = v.radiology_result_id
                    """,
                    rad_updates,
                    page_size=args.batch_size,
                )
                execute_values(
                    cur,
                    """
                    INSERT INTO healthcare.file_assets (
                        patient_id, source_table, source_id, file_kind, mime_type,
                        file_path, file_size_bytes, checksum_sha256, is_dirty
                    ) VALUES %s
                    """,
                    rad_assets,
                    page_size=args.batch_size,
                )

        conn.commit()
        print(f"[ok] generated lab artifacts: {len(lab_rows)}")
        print(f"[ok] generated radiology artifacts: {len(rad_rows)}")
        print(f"[ok] output directory: {output_dir}")
    finally:
        conn.close()

    return 0


if __name__ == "__main__":
    sys.exit(main())
