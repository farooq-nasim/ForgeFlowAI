# Pre-Merge Checklist (flowai_v2)

Use this before merging any backend/frontend changes affecting ingest, setup, or Bronze Viewer.

## 1) Static + unit checks

```bash
cd /Users/fnasim/AgenticFlow/MeridianFlowAI/flowai_v2/backend
source .venv/bin/activate
python -m pytest -q
python -m ruff check app tests
python -m mypy app
```

## 2) Restart app stack

```bash
bash /Users/fnasim/AgenticFlow/MeridianFlowAI/flowai_v2/stop-all.sh
bash /Users/fnasim/AgenticFlow/MeridianFlowAI/flowai_v2/start-all.sh
curl -sS http://127.0.0.1:8110/health
```

Expected: `status=ok`.

## 3) Tenant + domain sanity

```bash
curl -sS "http://127.0.0.1:8110/api/v1/setup/tenants"
curl -sS "http://127.0.0.1:8110/api/v1/setup/config?tenant_id=HC_Group"
```

Expected: correct tenant list and expected domains (for example `patient`, `hospitals` for `HC_Group`).

## 4) Bronze visibility sanity

```bash
curl -sS "http://127.0.0.1:8110/api/v1/bronze/datasets?tenant_id=HC_Group&domain_id=patient"
curl -sS "http://127.0.0.1:8110/api/v1/bronze/datasets?tenant_id=HC_Group&domain_id=hospitals"
```

Expected: known dataset counts per domain (no unexpected empty results for active domain).

## 5) Source segregation sanity (metadata/profile/glossary)

```bash
curl -sS "http://127.0.0.1:8110/api/v1/bronze/metadata?tenant_id=HC_Group&domain_id=patient&source_name=West_Health"
curl -sS "http://127.0.0.1:8110/api/v1/bronze/glossary?tenant_id=HC_Group&domain_id=patient&source_name=West_Health"
```

Expected: records belong only to selected source.

## 6) Idempotent ingest sanity

Run the same ingest twice for the same source payload.

Expected on repeated run:
- `status=completed`
- `writes=0`
- `writes_skipped_duplicates > 0`
- logs contain: `Skipped bronze write (duplicate payload)`

## 7) UI cache bust check

If frontend JS/CSS changed, confirm version bump in:

- `/Users/fnasim/AgenticFlow/MeridianFlowAI/flowai_v2/frontend/index.html`

Then hard-refresh browser once.

## 8) Final regression scan

Verify in UI:

1. Ingest tenant switch updates domain list correctly.
2. Bronze Viewer loads rows for selected tenant/domain.
3. Bronze source filter constrains Metadata/Profile/Glossary correctly.
4. No duplicate source/domain context drift after refresh.
