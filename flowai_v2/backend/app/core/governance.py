from __future__ import annotations

import re
from typing import Any

from fastapi import HTTPException, Request

_SCOPE_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_\-]{0,62}$")


def validate_scope_value(value: str, field: str) -> str:
    v = str(value or "").strip()
    if not v:
        raise HTTPException(status_code=400, detail=f"{field} is required")
    if not _SCOPE_RE.match(v):
        raise HTTPException(status_code=400, detail=f"invalid {field}: '{v}'")
    return v


def enforce_actor_scope(
    request: Request,
    *,
    tenant_id: str,
    domain_id: str,
    data_product_id: str,
    action: str,
) -> dict[str, Any]:
    """Phase 3 guardrails.

    Backward compatible: if scope headers are absent, allow.
    If headers are present, enforce ABAC rules.
    """

    tenant_id = validate_scope_value(tenant_id, "tenant_id")
    domain_id = validate_scope_value(domain_id, "domain_id")
    data_product_id = validate_scope_value(data_product_id, "data_product_id")

    hdr_tenant = str(request.headers.get("x-tenant-id") or "").strip()
    hdr_domain = str(request.headers.get("x-domain-id") or "").strip()
    hdr_product = str(request.headers.get("x-data-product-id") or "").strip()
    role = str(request.headers.get("x-role") or "").strip().lower() or "standard"
    can_cross_domain = str(request.headers.get("x-can-cross-domain") or "false").strip().lower() in {"1", "true", "yes"}

    if not hdr_tenant and not hdr_domain and not hdr_product:
        return {
            "tenant_id": tenant_id,
            "domain_id": domain_id,
            "data_product_id": data_product_id,
            "role": role,
            "cross_domain": can_cross_domain,
            "enforced": False,
            "action": action,
        }

    if role == "platform_admin":
        return {
            "tenant_id": tenant_id,
            "domain_id": domain_id,
            "data_product_id": data_product_id,
            "role": role,
            "cross_domain": can_cross_domain,
            "enforced": True,
            "action": action,
        }

    if hdr_tenant and hdr_tenant != tenant_id:
        raise HTTPException(status_code=403, detail=f"forbidden scope: tenant mismatch for action={action}")

    if hdr_domain and hdr_domain != domain_id and not can_cross_domain:
        raise HTTPException(status_code=403, detail=f"forbidden scope: domain mismatch for action={action}")

    if hdr_product and hdr_product != data_product_id and role not in {"domain_steward", "platform_admin"} and not can_cross_domain:
        raise HTTPException(status_code=403, detail=f"forbidden scope: data product mismatch for action={action}")

    return {
        "tenant_id": tenant_id,
        "domain_id": domain_id,
        "data_product_id": data_product_id,
        "role": role,
        "cross_domain": can_cross_domain,
        "enforced": True,
        "action": action,
    }
