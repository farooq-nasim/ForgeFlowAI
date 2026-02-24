---
name: ai-pipeline-testing-self-healing
description: Design, implement, and run deterministic testing and self-healing controls for Python LangGraph AI/data pipelines across component, API, and end-to-end layers, including multi-tenant isolation, multi-user concurrency, billion-row performance budgets, LLM (Ollama/OpenAI) evaluation, scikit-learn model validation, and production reliability gates. Use when users ask for code quality gates, load/stress/soak testing, tenant-safe testing, LLM/ML evals, release criteria, incident auto-recovery, or resilient data product validation for bronze/silver/gold/domain APIs and BI outputs.
---

# Ai Pipeline Testing Self Healing

## Overview

Build a policy-driven, deterministic test and recovery system for AI + data pipelines.
Prioritize release-blocking checks for correctness, isolation, and performance, then layer AI-assisted exploration and remediation on top.

## Workflow

1. Map scope and critical flows.
- Identify flows by layer: ingest -> transform -> aggregate -> gold -> API -> BI.
- Record tenant boundaries and user concurrency assumptions.
- Define release gates early: schema, quality, latency, error rate, and cost.

2. Build deterministic gates first.
- Run code quality and contract checks before LLM/ML quality scoring.
- Treat deterministic failures as blocking.
- Keep LLM-as-judge outputs advisory unless mapped to objective metrics.

3. Add scale and reliability tests.
- Execute tenant-mix load tests (many small tenants + few heavy tenants).
- Run soak tests for long-lived stability and memory/queue growth.
- Validate query-plan regressions for large tables and skewed partitions.

4. Implement bounded self-healing loops.
- Detect -> classify -> heal -> verify -> learn.
- Allow retries/fallbacks/quarantine/replay only under explicit policy limits.
- Require post-heal validation before writing or promoting outputs.

5. Observe and iterate.
- Emit per-tenant telemetry, run-level audit events, and recovery outcomes.
- Track MTTR, auto-heal success rate, false-heal rate, and regression trends.
- Promote recurring manual mitigations into deterministic runbooks.

## Module Map

Use these modules together; skip only modules that are clearly out-of-scope for the request.

### 1. Code Quality Gates
- Target: Python backend in `flowai_v2/backend`.
- Run static checks, tests, and API contracts before any scale tests.
- Minimum baseline:
```bash
cd flowai_v2/backend
python3 -m pytest -q
python3 -m py_compile app/agents/ingest_agent.py
```
- If `ruff` and `mypy` are installed, include:
```bash
cd flowai_v2/backend
ruff check app tests
mypy app
```

### 2. LangGraph Agent Testing
- Test each node as deterministic Python logic.
- Validate graph routing rules for success, approval, and failure paths.
- For `app/agents/ingest_agent.py`, include:
- Tenant/source scope mismatch tests.
- Policy gate approval-required routing tests.
- Quality/contract gate fail-and-stop tests.
- Retry/fallback policy behavior under transient failures.

### 3. LLM Evaluation (Ollama + OpenAI)
- Keep a versioned eval set for extraction/annotation and transformation prompts.
- Compare provider/model/prompt versions with objective metrics:
- Parse success
- Precision/recall/F1 on structured outputs
- Latency and cost budget adherence
- Do not gate releases on subjective model preference alone.

### 4. Scikit-Learn Modeling Validation
- Add data leakage checks and reproducibility checks (fixed seeds).
- Validate offline metrics by domain and tenant segments.
- Add train/serve skew and drift checks before promoting model artifacts.

### 5. Multi-Tenant + Multi-User Stress Testing
- Simulate tenant mixes and user concurrency against critical API endpoints.
- Validate SLOs by tenant class (small/medium/elephant).
- Watch p95/p99 latency, error rate, throughput, queue lag, and lock contention.
- For billion-row scenarios, include partition-skew and hot-tenant workloads.

### 6. Gold Layer, Data Products, BI, and API Validation
- Reconcile source-to-gold totals and KPI aggregates.
- Ensure metric definitions are consistent across SQL, API, and dashboard layers.
- Add snapshot/visual checks for critical BI surfaces when frontend exists.

### 7. Self-Healing Implementation
- Use policy classes: `transient`, `data_issue`, `model_issue`, `capacity_issue`, `code_bug`.
- Permit only bounded actions:
- Retries with exponential backoff and jitter
- Provider/model fallback under thresholds
- Prompt rollback to last-known-good
- Tenant partition quarantine
- Partial replay from checkpoints
- Enforce post-heal validation before commit/publish.

## Decision Rules

Use this release policy unless the user provides stricter criteria:
- `Block release` on deterministic correctness, contract, isolation, or SLO regression failures.
- `Allow release with warning` only for non-blocking advisory AI-eval changes.
- `Escalate to human` for unresolved self-heal attempts, repeat failures, or compliance-sensitive datasets.

## References

- Use `references/testing-matrix.md` for module coverage and acceptance criteria.
- Use `references/self-healing-policies.md` for policy schema and action boundaries.
- Use `references/implementation-roadmap.md` for phased rollout in this repository.

## Scripts

- Use `scripts/run_reliability_gates.sh` to run the baseline deterministic checks.
- Use `scripts/generate_recovery_policy.py` to create a starter self-healing policy JSON from CLI options.

## Output Contract

When asked to implement testing/reliability work, return:
1. A concrete test plan by module with pass/fail criteria.
2. Exact commands run and key metrics observed.
3. Findings ordered by severity.
4. Self-healing policy changes with explicit safety bounds.
5. Remaining risks and next actions.
