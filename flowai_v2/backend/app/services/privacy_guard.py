from __future__ import annotations

import hashlib
import re
from typing import Any


DEFAULT_PRIVACY_CONFIG = {
    "bronze_pii_phi_mode": "off",  # off | detect_only | mask_on_write
    "mask_strategy": "partial",  # partial | hash
    "detect_with_llm": False,  # phase 1: reserved for future
    "pii_confidence_threshold": 0.85,  # phase 1: reserved for future scoring
}


EMAIL_RE = re.compile(r"^[A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,}$", re.IGNORECASE)
PHONE_RE = re.compile(r"^\+?[0-9\-\s().]{7,20}$")
SSN_RE = re.compile(r"^\d{3}-?\d{2}-?\d{4}$")
DOB_RE = re.compile(r"^(19|20)\d{2}[-/](0[1-9]|1[0-2])[-/](0[1-9]|[12]\d|3[01])$")
MRN_RE = re.compile(r"^[A-Z0-9\-]{6,20}$", re.IGNORECASE)

COLUMN_HINTS = {
    "email": "pii",
    "e_mail": "pii",
    "mail": "pii",
    "phone": "pii",
    "mobile": "pii",
    "ssn": "pii",
    "social_security": "pii",
    "national_id": "pii",
    "passport": "pii",
    "first_name": "pii",
    "last_name": "pii",
    "full_name": "pii",
    "name": "pii",
    "address": "pii",
    "dob": "phi",
    "birth": "phi",
    "diagnosis": "phi",
    "icd": "phi",
    "condition": "phi",
    "mrn": "phi",
    "medical_record": "phi",
    "patient": "phi",
}


def normalize_privacy_config(raw: dict[str, Any] | None) -> dict[str, Any]:
    cfg = dict(DEFAULT_PRIVACY_CONFIG)
    if isinstance(raw, dict):
        cfg.update(raw)
    mode = str(cfg.get("bronze_pii_phi_mode") or "off").strip().lower()
    if mode not in {"off", "detect_only", "mask_on_write"}:
        mode = "off"
    strategy = str(cfg.get("mask_strategy") or "partial").strip().lower()
    if strategy not in {"partial", "hash"}:
        strategy = "partial"
    cfg["bronze_pii_phi_mode"] = mode
    cfg["mask_strategy"] = strategy
    cfg["detect_with_llm"] = bool(cfg.get("detect_with_llm"))
    threshold_raw: Any = cfg.get("pii_confidence_threshold", 0.85)
    try:
        cfg["pii_confidence_threshold"] = float(threshold_raw)
    except Exception:
        cfg["pii_confidence_threshold"] = 0.85
    return cfg


def _match_category(column: str, value: Any) -> str | None:
    col = str(column or "").strip().lower()
    text = str(value or "").strip()
    if not text:
        return None

    for hint, category in COLUMN_HINTS.items():
        if hint in col:
            return category

    if EMAIL_RE.match(text):
        return "pii"
    if SSN_RE.match(text):
        return "pii"
    if PHONE_RE.match(text) and len(re.sub(r"\D", "", text)) >= 7:
        return "pii"
    if DOB_RE.match(text):
        return "phi"
    if "mrn" in col and MRN_RE.match(text):
        return "phi"
    return None


class PrivacyGuard:
    def detect(self, rows: list[dict[str, Any]]) -> dict[str, Any]:
        findings: dict[str, dict[str, Any]] = {}
        categories: set[str] = set()
        for row in rows:
            if not isinstance(row, dict):
                continue
            for column, value in row.items():
                category = _match_category(str(column), value)
                if not category:
                    continue
                categories.add(category)
                bucket = findings.setdefault(str(column), {"category": category, "hits": 0})
                bucket["hits"] = int(bucket.get("hits") or 0) + 1
                if bucket["category"] != category:
                    bucket["category"] = "phi" if "phi" in {bucket["category"], category} else "pii"
        return {
            "columns": findings,
            "column_count": len(findings),
            "categories": sorted(categories),
        }

    def mask_rows(
        self,
        rows: list[dict[str, Any]],
        detection: dict[str, Any],
        strategy: str = "partial",
    ) -> tuple[list[dict[str, Any]], int]:
        columns = set((detection.get("columns") or {}).keys())
        if not columns:
            return rows, 0
        masked_count = 0
        masked_rows: list[dict[str, Any]] = []
        for row in rows:
            if not isinstance(row, dict):
                masked_rows.append(row)
                continue
            out = dict(row)
            for col in columns:
                if col not in out:
                    continue
                before = out[col]
                after = self._mask_value(before, strategy=strategy)
                if after != before:
                    masked_count += 1
                out[col] = after
            masked_rows.append(out)
        return masked_rows, masked_count

    def _mask_value(self, value: Any, strategy: str = "partial") -> Any:
        if value is None:
            return value
        text = str(value)
        if strategy == "hash":
            digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
            return f"hash_{digest}"
        # Partial masking: preserve tiny structure for debugging without exposing identity.
        if "@" in text and EMAIL_RE.match(text):
            local, _, domain = text.partition("@")
            if len(local) <= 1:
                return "*@" + domain
            return f"{local[:1]}***@{domain}"
        digits = re.sub(r"\D", "", text)
        if len(digits) >= 7:
            return "*" * max(0, len(text) - 2) + text[-2:]
        if len(text) <= 2:
            return "*" * len(text)
        return text[:1] + ("*" * (len(text) - 2)) + text[-1:]


def get_privacy_guard() -> PrivacyGuard:
    return PrivacyGuard()
