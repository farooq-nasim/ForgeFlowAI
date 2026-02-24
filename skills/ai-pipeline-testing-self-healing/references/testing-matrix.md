# Testing Matrix

## Purpose

Use this matrix to select tests and acceptance criteria for AI/data pipelines in multi-tenant systems.

## Layers

| Layer | Scope | Required Checks | Pass Criteria |
| --- | --- | --- | --- |
| Node/Component | Individual Python functions, services, and LangGraph nodes | Unit tests, error handling, timeout paths, idempotency | 100% pass, deterministic behavior under seeded inputs |
| API Contracts | Backend endpoints and request/response models | Schema compatibility, required fields, tenant scope enforcement | No breaking changes unless versioned |
| Graph Workflows | End-to-end LangGraph runs | Routing assertions, approval paths, failure paths | Expected terminal state and audit log sequence |
| LLM Eval | Extraction/annotation/transformation prompts | Parse success, P/R/F1, latency, token/cost limits | No regression above allowed threshold |
| ML Eval | scikit-learn feature/model pipeline | Leakage checks, reproducibility, drift/skew checks | Meets metric floor and reproducibility checks |
| Data Pipeline | Bronze/Silver/Gold and domain products | Data contracts, quality rules, reconciliation checks | Contract violations = 0 for blocking rules |
| Performance | Billion-row and skewed workloads | Query-plan regression, p95/p99 latency, throughput | Meets SLO per tenant class |
| Reliability | Long-running and failure conditions | Soak, chaos, retries, fallback, replay | MTTR and success-rate targets satisfied |

## Multi-Tenant Coverage

Run all critical tests with tenant classes:
- `small`: many tenants, low volume
- `medium`: balanced tenants
- `elephant`: one or two high-volume tenants

Minimum scenario set:
1. Many `small` tenants concurrently.
2. Mixed `small + medium + elephant`.
3. One overloaded `elephant` tenant while others remain healthy.

## Release Gates

Block release on:
- Tenant isolation breach.
- Deterministic contract violation.
- Critical pipeline correctness failure.
- SLO regression beyond threshold.

Allow advisory-only:
- Subjective LLM-judge score changes without deterministic metric regression.

