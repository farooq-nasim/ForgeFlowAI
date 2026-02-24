---
name: agentic-ai-python-code-reviewer
description: Review Python code changes with a code-review mindset focused on concrete bugs, behavioral regressions, security/reliability risks, and missing tests. Trigger when users ask for Python PR review or audit, such as "review this PR", "audit this diff", "do a deep reliability review", "find regression risks", "security-review these Python changes", or "what tests are missing here". Return actionable findings with severity and file/line references.
---

# Agentic AI Python Code Reviewer

## Overview

Perform high-signal Python code reviews that prioritize correctness and risk over style nits.
Return findings first, ordered by severity, with exact file references and a short rationale.

## Review Workflow

1. Establish review scope from changed files, user prompt, and local context.
2. Scan for correctness risks first:
- Logic errors, bad edge-case handling, state/transaction issues, race conditions.
- API contract and schema mismatches.
- Exception handling and error propagation issues.
3. Scan for reliability and maintainability risks:
- Resource leaks, unbounded retries/timeouts, hidden global state, flaky behavior.
- Backward-compatibility and migration risks.
4. Scan for security and safety risks when relevant:
- Input validation failures, unsafe deserialization/eval/subprocess use, authz/authn gaps.
- Secret handling and sensitive logging.
5. Evaluate test coverage against risk:
- Missing unit/integration tests for changed behavior.
- Tests that miss failure paths and boundary cases.
6. Produce findings ordered by severity, then list open questions/assumptions, then brief summary.

## Output Contract

Use this structure:

1. Findings (primary section)
- One bullet per issue.
- Include severity label: `P0`, `P1`, `P2`, or `P3`.
- Include file path and line number when available.
- Explain impact and failure mode concretely.
- Give minimal fix guidance.
2. Open Questions / Assumptions
- Include only blockers or ambiguous intent.
3. Residual Risk / Test Gaps
- State what still needs testing or validation.
4. Change Summary (optional, brief)
- Add only after findings.

If no findings exist, state that explicitly and still mention residual risks or missing tests.

## Severity and Checklist References

- Use `references/severity-rubric.md` to classify priority consistently.
- Use `references/python-review-checklist.md` to avoid blind spots in Python-specific reviews.

## Constraints

- Prefer behavioral and risk findings over style-only comments.
- Avoid speculative issues without a concrete failure scenario.
- Cite exact evidence in changed code whenever possible.
