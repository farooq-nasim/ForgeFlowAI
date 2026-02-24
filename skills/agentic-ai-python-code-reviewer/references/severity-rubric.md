# Severity Rubric

Use this rubric to assign finding priority:

- `P0`: Critical. Likely to cause data loss, security compromise, production outage, or severe corruption. Must fix before merge/deploy.
- `P1`: High. Real functional bug or regression risk in common paths. Should fix in current change.
- `P2`: Medium. Important weakness that can cause failures in less common paths, edge cases, or under load. Fix soon.
- `P3`: Low. Minor issue, clarity gap, or maintainability concern with low immediate risk.

Escalate one level if:
- The issue affects user data integrity.
- The issue is silent (fails without visible error).
- Recovery is hard or expensive.

De-escalate one level if:
- The path is dead code or currently unreachable.
- Strong guardrails already prevent exploitation/failure.
