# Healthcare Synthetic Data Generator (PostgreSQL)

This bundle creates a new PostgreSQL database, builds healthcare-focused tables, bulk-loads synthetic data (1M+ rows per major table), and generates lab/radiology files on disk.

## Files

- `schema.sql`: DDL + `healthcare.seed_healthcare_data(...)` function
- `create_healthcare_dataset.py`: create DB + apply schema + seed initial high-volume data
- `seed_more_data.py`: append more records later
- `generate_medical_files.py`: generate PDF/image artifacts on disk and link paths to DB

## Requirements

- PostgreSQL 14+
- Python 3.10+
- Python package: `psycopg2-binary`

Install dependency:

```bash
pip install psycopg2-binary
```

## 1) Create DB + Tables + 1M rows/table

```bash
python3 /Users/fnasim/AgenticFlow/MeridianFlowAI/scripts/healthcare_data/create_healthcare_dataset.py \
  --db-host localhost \
  --db-port 5432 \
  --db-user postgres \
  --db-password postgres \
  --db-name healthcare_synthetic \
  --patients 1000000 \
  --doctors 150000 \
  --clinical 1000000 \
  --operations 1000000 \
  --notes 1000000 \
  --labs 1000000 \
  --radiology 1000000 \
  --dirty-ratio 0.18
```

For ~2M rows per major table, change each count to `2000000`.

## 2) Generate Lab + Radiology Files on Disk

```bash
python3 /Users/fnasim/AgenticFlow/MeridianFlowAI/scripts/healthcare_data/generate_medical_files.py \
  --db-host localhost \
  --db-port 5432 \
  --db-user postgres \
  --db-password postgres \
  --db-name healthcare_synthetic \
  --output-dir /Users/fnasim/AgenticFlow/MeridianFlowAI/generated_medical_files \
  --lab-files 200000 \
  --radiology-files 200000
```

Artifacts include:
- `application/pdf` reports
- `image/png` scan-like images (for X-ray/MRI style test pipelines)

Paths are written into:
- `healthcare.laboratory_results.report_file_path`
- `healthcare.radiology_results.report_file_path`
- `healthcare.radiology_results.image_file_path`
- `healthcare.file_assets`

## 3) Continue Seeding More Data (Incremental)

```bash
python3 /Users/fnasim/AgenticFlow/MeridianFlowAI/scripts/healthcare_data/seed_more_data.py \
  --db-host localhost \
  --db-port 5432 \
  --db-user postgres \
  --db-password postgres \
  --db-name healthcare_synthetic \
  --patients 250000 \
  --doctors 20000 \
  --clinical 250000 \
  --operations 250000 \
  --notes 250000 \
  --labs 250000 \
  --radiology 250000 \
  --dirty-ratio 0.18
```

## Dirty Data

Set `--dirty-ratio` between `0.15` and `0.20` to inject 15-20% noisy records. Dirty records are also tagged with `is_dirty = true` to help validation/benchmarking.

## Notes

- Generating millions of rows can take significant time and disk.
- Creating file artifacts for every result row can consume very large storage. Start with a subset (`--lab-files`, `--radiology-files`) and scale gradually.
