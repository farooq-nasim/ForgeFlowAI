# FlowAI v2 Implementation Tracker

Purpose: prevent missed contract items across phases.

## Phase 1 (Bronze Privacy Guard)
- [x] Setup config supports `privacy` section with defaults.
- [x] Setup UI allows selecting Bronze privacy mode and mask strategy.
- [x] Ingest Bronze write supports:
  - [x] `off`
  - [x] `detect_only`
  - [x] `mask_on_write`
- [x] PII/PHI detection logs appear in run logs.
- [x] Masking stats recorded in run stats.
- [x] Privacy actions recorded in audit trail.

## Phase 2 (Bronze to Silver Quality + Mapping)
- [ ] Move schema mapping gate to Bronze->Silver transformation.
- [ ] Move quality gate to Bronze->Silver transformation.
- [ ] Add Silver transform run orchestration with approval hooks.
- [ ] Add UI page actions and run traces for Silver transform.

## Phase 3 (Domain Isolation Hardening)
- [ ] Enforce domain scoped reads/writes in every API endpoint.
- [ ] Add guardrails for cross-domain run/source mismatches.
- [ ] Add domain-level RBAC stubs for future identity integration.
- [ ] Add regression tests for tenant+domain isolation.

## Phase 4 (Gold + ML Agents)
- [ ] Gold curation contracts and SLA checks.
- [ ] Feature/ML dataset packaging jobs.
- [ ] Model lineage registration.
- [ ] Approval-aware promotion workflow (Silver->Gold->ML).
