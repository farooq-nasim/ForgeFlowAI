# Self-Healing Policies

## Control Loop

Implement this sequence for each critical stage:
1. Detect failure or drift.
2. Diagnose category.
3. Apply bounded recovery action.
4. Verify post-heal quality and safety gates.
5. Learn by recording outcome and promoting stable rules.

## Failure Categories

- `transient`: timeout, temporary network error, rate-limit response
- `data_issue`: schema drift, missing fields, contract violations
- `model_issue`: malformed output, low confidence, elevated hallucination risk
- `capacity_issue`: queue lag, lock contention, resource exhaustion
- `code_bug`: deterministic logic failure

## Allowed Actions by Category

| Category | Allowed Actions | Forbidden Actions |
| --- | --- | --- |
| transient | bounded retry with jitter, provider retry, fallback endpoint | unbounded retries |
| data_issue | quarantine partition/batch, route to approval queue | silent write to gold |
| model_issue | fallback model, prompt rollback, confidence threshold route-to-human | auto-approve unsafe output |
| capacity_issue | throttling, backpressure, partial defer/replay | bypassing tenant limits |
| code_bug | fail fast, rollback, escalate | speculative auto-patch in prod |

## Required Limits

Set explicit defaults:
- `max_retries`: 3
- `max_retry_window_seconds`: 300
- `max_auto_fallbacks`: 1
- `max_auto_replays`: 1
- `max_cost_increase_pct`: 20
- `quarantine_ttl_minutes`: 60

## Verification Gates

Require all before recovery is marked successful:
- Deterministic schema/contract checks pass.
- Tenant boundaries remain intact.
- No blocked quality rules violated.
- SLO is within degraded-mode budget.

## Escalation Rules

Escalate to human when:
- Recovery attempts exceed policy bounds.
- Same incident repeats N times in 24h.
- Compliance-sensitive or high-risk domain data is impacted.

