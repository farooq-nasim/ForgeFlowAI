# MeridianFlowAI Product Architecture (Portable/Open)

## Goals
- One ingest surface for databases, files, APIs, and extracted text/image data.
- Bronze tables stay raw + traceable with standardized lineage.
- Quality rules are selected by source type profile and can be overridden per run.
- Keep storage and orchestration portable (Iceberg + SQL metadata).

## Bronze Design
- Namespace: `bronze` (or caller-provided namespace).
- Table naming is deterministic and collision-safe:
  - `<source_type>__<source_name>__<dataset_name>__<hash8>`
- Every ingested row includes lineage columns:
  - `_source_type`
  - `_source_name`
  - `_source_path_or_table`
  - `_ingest_mode`
  - `_quality_profile`
  - `_record_hash`
  - `_ingested_at`

This keeps all source modalities consistent and enables downstream automation without hard-coded source logic.

## Quality Profile Routing
- Profiles are stored in `public.quality_profiles`.
- Per-rule telemetry is stored in `public.quality_rule_results`.
- Profile resolution order:
1. Explicit `profile_id` from API request.
2. Lineage `_quality_profile` from Bronze table.
3. Active profile for canonical `_source_type`.
4. Family fallback (for example DB -> relational profile, JSON -> semi-structured profile).

## Agent Preference Layer
- Preferences are stored in `public.quality_preferences` and resolved by scope:
  - `project` / `user` / `tenant` / `global`
- Resolution order:
1. Explicit request scope
2. `project:default`
3. `tenant:default`
4. `global:default`
- Preference payload can set:
  - `preferred_profile_id`
  - `rule_overrides`
  - `mode` (`cost_optimized`, `accuracy_optimized`, `explainability_optimized`)
  - `style` (`strict`, `balanced`, `lenient`)
  - `explanation_level` (`short`, `detailed`)

## Canonical Source Types
- Source aliases normalize into:
  - `postgresql`, `mysql`, `sqlite`, `csv`, `json`, `text`, `rest_api`
- This allows new connectors to plug in with alias mapping instead of pipeline rewrites.

## Portability Notes
- Lakehouse data path and catalog remain externalized.
- Quality profile seed is idempotent at backend startup.
- API contracts remain generic (`source_id`, namespace, tables/files list, optional profile override).
