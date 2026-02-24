#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path


def build_policy(args: argparse.Namespace) -> dict:
    return {
        "policy_version": "1.0",
        "tenant_scope": args.tenant_scope,
        "limits": {
            "max_retries": args.max_retries,
            "max_retry_window_seconds": args.max_retry_window_seconds,
            "max_auto_fallbacks": args.max_auto_fallbacks,
            "max_auto_replays": args.max_auto_replays,
            "max_cost_increase_pct": args.max_cost_increase_pct,
            "quarantine_ttl_minutes": args.quarantine_ttl_minutes,
        },
        "verification_gates": {
            "require_schema_contract_pass": True,
            "require_tenant_isolation_pass": True,
            "require_blocking_quality_rules_pass": True,
        },
        "categories": {
            "transient": {
                "allowed_actions": ["retry_with_backoff", "provider_retry", "fallback_model"],
                "forbidden_actions": ["unbounded_retry"],
            },
            "data_issue": {
                "allowed_actions": ["quarantine_batch", "route_to_approval"],
                "forbidden_actions": ["silent_promote_to_gold"],
            },
            "model_issue": {
                "allowed_actions": ["fallback_model", "rollback_prompt", "route_to_human"],
                "forbidden_actions": ["auto_approve_low_confidence"],
            },
            "capacity_issue": {
                "allowed_actions": ["apply_backpressure", "throttle_tenant", "defer_and_replay"],
                "forbidden_actions": ["disable_tenant_limits"],
            },
            "code_bug": {
                "allowed_actions": ["fail_fast", "rollback", "escalate"],
                "forbidden_actions": ["runtime_autopatch_production"],
            },
        },
        "escalation": {
            "on_recovery_exhaustion": True,
            "on_repeat_incident_within_24h": args.repeat_threshold_24h,
            "on_sensitive_domain_data": True,
        },
    }


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Generate starter self-healing recovery policy JSON.")
    p.add_argument("--output", required=True, help="Output JSON file path.")
    p.add_argument("--tenant-scope", default="default", help="Tenant scope: default, all, or explicit tenant id.")
    p.add_argument("--max-retries", type=int, default=3)
    p.add_argument("--max-retry-window-seconds", type=int, default=300)
    p.add_argument("--max-auto-fallbacks", type=int, default=1)
    p.add_argument("--max-auto-replays", type=int, default=1)
    p.add_argument("--max-cost-increase-pct", type=int, default=20)
    p.add_argument("--quarantine-ttl-minutes", type=int, default=60)
    p.add_argument("--repeat-threshold-24h", type=int, default=3)
    return p.parse_args()


def main() -> None:
    args = parse_args()
    policy = build_policy(args)
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(policy, indent=2) + "\n", encoding="utf-8")
    print(f"[OK] Wrote policy: {out}")


if __name__ == "__main__":
    main()

