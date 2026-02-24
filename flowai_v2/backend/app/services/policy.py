from __future__ import annotations

from app.models.domain import IngestPolicy


class PolicyDecision:
    def __init__(self, requires_approval: bool, reason: str | None = None):
        self.requires_approval = requires_approval
        self.reason = reason


class PolicyEngine:
    """Deterministic policy checks before side effects."""

    def evaluate_ingest(self, policy: IngestPolicy, schema_breaking: bool = False) -> PolicyDecision:
        if schema_breaking and policy.require_approval_on_schema_break:
            return PolicyDecision(True, "Schema-breaking change requires human approval")
        return PolicyDecision(False)
