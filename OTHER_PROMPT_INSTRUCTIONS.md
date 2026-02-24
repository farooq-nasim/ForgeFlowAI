# Instructions for Parallel Prompt (Updated, Safe for Current Branch)

## Goal

Continue improvements in `flowai_v2` without breaking:

1. tenant/domain context behavior in UI
2. Bronze Viewer source/domain filtering behavior
3. idempotent Bronze ingest (duplicate payload skip)

This file supersedes older notes.

## Current State (Already Implemented)

### Core ingest/bronze behavior

1. Bronze ingest is deterministic-first and domain-scoped.
2. Duplicate payload protection is implemented at Bronze write:
   - Fingerprints are persisted in `public.bronze_ingest_fingerprints`
   - Duplicate dataset payloads are skipped
   - Run stats include `writes_skipped_duplicates`
3. Bronze writes should only occur for new payload fingerprints.

### UI behavior

1. Tenant selection is dropdown-driven across major panels.
2. Ingest/Mapping/Quality/Contracts tenant switches reload tenant setup context.
3. Bronze Viewer is tenant+domain scoped and can auto-fallback to a domain with data.
4. Bronze special views (`Metadata`, `Profile`, `Glossary`) are source-segregated.
5. Metadata/Glossary APIs support `source_name` filtering.

### API additions

1. `GET /api/v1/setup/tenants`
2. `POST /api/v1/setup/tenants/merge`
3. `GET /api/v1/bronze/glossary`
4. `GET /api/v1/bronze/metadata` supports `source_name`
5. `GET /api/v1/bronze/glossary` supports `source_name`

## Hard Constraints

1. Do not modify anything under:
   - `skills/ai-pipeline-testing-self-healing/`
   unless explicitly requested.

2. Treat these files as high-risk for regressions; edit only when required:
   - `flowai_v2/frontend/js/components/system.js`
   - `flowai_v2/frontend/js/components/bronze.js`
   - `flowai_v2/frontend/js/main.js`
   - `flowai_v2/backend/app/agents/ingest_agent.py`
   - `flowai_v2/backend/app/api/bronze.py`
   - `flowai_v2/backend/app/services/repository.py`

3. Preserve behavior:
   - Tenant/domain dropdowns must remain synchronized.
   - Bronze dataset rows must be visible for correct tenant/domain.
   - `Metadata/Profile/Glossary` must respect source filter.
   - Repeat ingest of identical payload must no-op at Bronze write.

## Safe Focus Order

1. Deterministic bug fixes
2. Type/lint fixes in lower-risk files
3. Higher-risk refactors only with explicit approval

## Preferred Validation (Small Batches)

Run after each small change set:

```bash
cd /Users/fnasim/AgenticFlow/MeridianFlowAI/flowai_v2/backend
source .venv/bin/activate
python -m pytest -q
python -m ruff check app tests
python -m mypy app
```

Then validate running app behavior:

```bash
bash /Users/fnasim/AgenticFlow/MeridianFlowAI/flowai_v2/stop-all.sh
bash /Users/fnasim/AgenticFlow/MeridianFlowAI/flowai_v2/start-all.sh
curl -sS http://127.0.0.1:8110/health
```

## Required Runtime Sanity Checks

### 1) Bronze visibility

```bash
curl -sS "http://127.0.0.1:8110/api/v1/bronze/datasets?tenant_id=HC_Group&domain_id=patient"
```

Expected: non-empty `items` when known data exists.

### 2) Source segregation in metadata/glossary

```bash
curl -sS "http://127.0.0.1:8110/api/v1/bronze/metadata?tenant_id=HC_Group&domain_id=patient&source_name=West_Health"
curl -sS "http://127.0.0.1:8110/api/v1/bronze/glossary?tenant_id=HC_Group&domain_id=patient&source_name=West_Health"
```

Expected: rows only for `West_Health`.

### 3) Idempotent ingest

Run same ingest twice for same source payload.

Expected on repeated run:
- `status=completed`
- `writes=0`
- `writes_skipped_duplicates > 0`
- log contains: `Skipped bronze write (duplicate payload)`

## Merge Safety

1. Keep edits minimal and thematic.
2. Do not revert unrelated user changes.
3. If conflict occurs in high-risk files:
   - preserve latest behavior-protecting logic
   - re-run runtime sanity checks above

## Notes for Future Prompt

If asked to change ingest semantics (append vs overwrite vs upsert), explicitly confirm expected behavior for:

1. database connectors (table extracts)
2. file/parquet uploads
3. duplicate payload handling
4. Bronze historical retention

