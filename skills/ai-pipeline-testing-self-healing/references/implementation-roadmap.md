# Implementation Roadmap (MeridianFlowAI)

## Phase 0: Baseline and Inventory

1. Confirm baseline commands in `flowai_v2/backend`.
2. Catalog critical flows:
- ingest agent path in `app/agents/ingest_agent.py`
- API endpoints in `app/api`
- quality and contract services in `app/services`
3. Define tenant classes and SLO budgets.

## Phase 1: Deterministic Gates in CI

1. Add required checks:
- unit/integration tests
- API contract tests
- tenant isolation checks
2. Publish pass/fail thresholds in CI output.
3. Fail pull requests on deterministic regressions.

## Phase 2: LangGraph + LLM Eval Coverage

1. Add graph-level tests for routing and terminal states.
2. Add fixed LLM eval datasets for extraction/annotation/transformation.
3. Compare Ollama/OpenAI with objective metrics and budget checks.

## Phase 3: Load, Soak, and Billion-Row Performance

1. Add tenant-mix concurrency tests against critical endpoints.
2. Add soak tests (6h, then 24h).
3. Capture query plan baselines for heavy transformations and aggregations.

## Phase 4: Self-Healing Controls

1. Add policy config for detect/diagnose/heal/verify.
2. Implement bounded retries, fallback, quarantine, and replay.
3. Enforce post-heal validation before write/publish.

## Phase 5: Operational Learning

1. Track MTTR, auto-heal success rate, false-heal rate.
2. Promote recurring manual incident steps into deterministic runbooks.
3. Review thresholds monthly per tenant class and workload growth.

