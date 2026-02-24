from __future__ import annotations

from pathlib import Path
from typing import Any
from uuid import uuid4

from app.core.config import get_settings
from app.models.domain import QualityCheckResult, QualitySeverity

settings = get_settings()


class QualityService:
    def __init__(self) -> None:
        pass

    _IDENTITY_KEY_CANDIDATES = ("patient_id", "client_id", "pat_id", "member_id", "person_id", "id")
    _IDENTITY_ATTR_CANDIDATES = ("first_name", "fname", "last_name", "lname", "dob", "date_of_birth", "email", "phone")

    def _dataset_dir(self, tenant_id: str, dataset_name: str, domain_id: str = "default", data_product_id: str = "default") -> Path:
        root = Path(settings.lakehouse_root).expanduser().resolve()
        scoped = root / tenant_id / domain_id / data_product_id / "bronze" / dataset_name
        legacy = root / tenant_id / "bronze" / dataset_name
        if scoped.exists() or not legacy.exists():
            return scoped
        return legacy

    def _load_preview_rows(
        self,
        tenant_id: str,
        dataset_name: str,
        domain_id: str = "default",
        data_product_id: str = "default",
        limit: int = 2000,
    ) -> list[dict[str, Any]]:
        ds_dir = self._dataset_dir(tenant_id, dataset_name, domain_id=domain_id, data_product_id=data_product_id)
        if not ds_dir.exists():
            return []

        parquet_files = sorted(ds_dir.glob("*.parquet"), key=lambda p: p.stat().st_mtime, reverse=True)
        if parquet_files:
            try:
                import pyarrow.dataset as ds  # type: ignore[import-untyped]

                table = ds.dataset(str(ds_dir), format="parquet").head(max(1, min(limit, 5000)))
                return table.to_pylist()
            except Exception:
                return []

        jsonl_files = sorted(ds_dir.glob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)
        if not jsonl_files:
            return []

        rows: list[dict[str, Any]] = []
        with jsonl_files[0].open("r", encoding="utf-8") as f:
            for i, line in enumerate(f):
                if i >= limit:
                    break
                line = line.strip()
                if not line:
                    continue
                try:
                    import json

                    obj = json.loads(line)
                    if isinstance(obj, dict):
                        rows.append(obj)
                except Exception:
                    continue
        return rows

    def _pick_identity_key(self, columns: list[str]) -> str | None:
        lower = {c.lower(): c for c in columns}
        for candidate in self._IDENTITY_KEY_CANDIDATES:
            if candidate in lower:
                return lower[candidate]
        fallback = next((c for c in columns if c.lower().endswith("_id")), None)
        return fallback

    def _identity_signature(self, row: dict[str, Any]) -> dict[str, str]:
        signature: dict[str, str] = {}
        for attr in self._IDENTITY_ATTR_CANDIDATES:
            value = next((row.get(k) for k in row.keys() if k.lower() == attr), None)
            if value is None:
                continue
            sval = str(value).strip().lower()
            if sval:
                signature[attr] = sval
        return signature

    def run_checks(
        self,
        tenant_id: str,
        domain_id: str,
        data_product_id: str,
        run_id: str,
        dataset_name: str,
        checks: list[str] | None = None,
    ) -> list[QualityCheckResult]:
        checks = checks or ["not_null", "unique"]
        rows = self._load_preview_rows(tenant_id, dataset_name, domain_id=domain_id, data_product_id=data_product_id)
        if not rows:
            return [
                QualityCheckResult(
                    check_id=str(uuid4())[:12],
                    tenant_id=tenant_id,
                    domain_id=domain_id,
                    data_product_id=data_product_id,
                    run_id=run_id,
                    dataset_name=dataset_name,
                    check_name="dataset_present",
                    severity=QualitySeverity.CRITICAL,
                    passed=False,
                    metric_value=0,
                    threshold="rows>0",
                    details={"reason": "dataset not found or unreadable"},
                )
            ]

        all_columns = sorted({k for r in rows for k in r.keys()})
        results: list[QualityCheckResult] = []

        if "not_null" in checks:
            null_count = 0
            total = 0
            for row in rows:
                for v in row.values():
                    total += 1
                    if v is None or (isinstance(v, str) and not v.strip()):
                        null_count += 1
            passed = null_count == 0
            results.append(
                QualityCheckResult(
                    check_id=str(uuid4())[:12],
                    tenant_id=tenant_id,
                    domain_id=domain_id,
                    data_product_id=data_product_id,
                    run_id=run_id,
                    dataset_name=dataset_name,
                    check_name="not_null",
                    severity=QualitySeverity.ERROR,
                    passed=passed,
                    metric_value={"null_count": null_count, "cells_scanned": total},
                    threshold={"null_count": 0},
                    details={"columns": all_columns[:30]},
                )
            )

        if "unique" in checks:
            key_col = None
            candidates = [c for c in all_columns if c.endswith("_id") or c in {"id", "patient_id", "client_id", "pat_id"}]
            if candidates:
                key_col = candidates[0]
            dup_count = 0
            scanned = 0
            if key_col:
                seen: set[str] = set()
                for row in rows:
                    value = row.get(key_col)
                    if value is None:
                        continue
                    scanned += 1
                    s = str(value)
                    if s in seen:
                        dup_count += 1
                    else:
                        seen.add(s)
            passed = (dup_count == 0) if key_col else True
            results.append(
                QualityCheckResult(
                    check_id=str(uuid4())[:12],
                    tenant_id=tenant_id,
                    domain_id=domain_id,
                    data_product_id=data_product_id,
                    run_id=run_id,
                    dataset_name=dataset_name,
                    check_name="unique",
                    severity=QualitySeverity.WARN if not key_col else QualitySeverity.ERROR,
                    passed=passed,
                    metric_value={"duplicates": dup_count, "rows_scanned": scanned, "key_column": key_col},
                    threshold={"duplicates": 0},
                    details={"note": "No key-like column found; uniqueness check skipped"} if not key_col else {},
                )
            )

        if "regex_match" in checks:
            # Lightweight signal: detect obvious malformed *_email fields.
            import re

            email_cols = [c for c in all_columns if "email" in c.lower()]
            invalid = 0
            scanned = 0
            p = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
            for row in rows:
                for c in email_cols:
                    v = row.get(c)
                    if v is None or not str(v).strip():
                        continue
                    scanned += 1
                    if not p.match(str(v)):
                        invalid += 1
            passed = invalid == 0
            results.append(
                QualityCheckResult(
                    check_id=str(uuid4())[:12],
                    tenant_id=tenant_id,
                    domain_id=domain_id,
                    data_product_id=data_product_id,
                    run_id=run_id,
                    dataset_name=dataset_name,
                    check_name="regex_match",
                    severity=QualitySeverity.WARN,
                    passed=passed,
                    metric_value={"invalid": invalid, "rows_scanned": scanned, "columns": email_cols},
                    threshold={"invalid": 0},
                    details={},
                )
            )

        if "value_in_set" in checks:
            # Lightweight canonical status check when "status" exists.
            status_col = next((c for c in all_columns if c.lower() == "status"), None)
            if status_col:
                allowed = {"active", "inactive", "pending", "closed"}
                invalid = 0
                scanned = 0
                for row in rows:
                    v = row.get(status_col)
                    if v is None or not str(v).strip():
                        continue
                    scanned += 1
                    if str(v).strip().lower() not in allowed:
                        invalid += 1
                passed = invalid == 0
                results.append(
                    QualityCheckResult(
                        check_id=str(uuid4())[:12],
                        tenant_id=tenant_id,
                        domain_id=domain_id,
                        data_product_id=data_product_id,
                        run_id=run_id,
                        dataset_name=dataset_name,
                        check_name="value_in_set",
                        severity=QualitySeverity.WARN,
                        passed=passed,
                        metric_value={"invalid": invalid, "rows_scanned": scanned, "column": status_col},
                        threshold={"invalid": 0, "allowed": sorted(allowed)},
                        details={},
                    )
                )
        if "identity_consistency" in checks:
            key_col = self._pick_identity_key(all_columns)
            conflicts = 0
            keys_scanned = 0
            conflict_examples: list[dict[str, Any]] = []
            if key_col:
                signatures_by_key: dict[str, dict[str, str]] = {}
                for row in rows:
                    key_value = row.get(key_col)
                    if key_value is None or not str(key_value).strip():
                        continue
                    identity_key = str(key_value).strip()
                    signature = self._identity_signature(row)
                    if not signature:
                        continue
                    keys_scanned += 1
                    if identity_key not in signatures_by_key:
                        signatures_by_key[identity_key] = signature
                        continue
                    prev = signatures_by_key[identity_key]
                    mismatch = [k for k in set(prev) & set(signature) if prev.get(k) != signature.get(k)]
                    if mismatch:
                        conflicts += 1
                        if len(conflict_examples) < 25:
                            conflict_examples.append(
                                {
                                    "identity_key": identity_key,
                                    "mismatched_fields": mismatch,
                                    "first": prev,
                                    "current": signature,
                                }
                            )
            passed = (conflicts == 0) if key_col else True
            results.append(
                QualityCheckResult(
                    check_id=str(uuid4())[:12],
                    tenant_id=tenant_id,
                    domain_id=domain_id,
                    data_product_id=data_product_id,
                    run_id=run_id,
                    dataset_name=dataset_name,
                    check_name="identity_consistency",
                    severity=QualitySeverity.WARN if not key_col else QualitySeverity.ERROR,
                    passed=passed,
                    metric_value={"conflicts": conflicts, "rows_scanned": keys_scanned, "key_column": key_col},
                    threshold={"conflicts": 0},
                    details={"examples": conflict_examples, "note": "No key-like column found; identity consistency skipped"} if not key_col else {"examples": conflict_examples},
                )
            )
        return results

    def run_cross_dataset_identity_checks(
        self,
        tenant_id: str,
        domain_id: str,
        data_product_id: str,
        run_id: str,
        dataset_names: list[str],
        limit_per_dataset: int = 2000,
    ) -> list[QualityCheckResult]:
        if len(dataset_names) < 2:
            return []

        profile_by_dataset: dict[str, dict[str, dict[str, str]]] = {}
        for dataset_name in dataset_names:
            rows = self._load_preview_rows(
                tenant_id=tenant_id,
                dataset_name=dataset_name,
                domain_id=domain_id,
                data_product_id=data_product_id,
                limit=limit_per_dataset,
            )
            if not rows:
                continue
            columns = sorted({k for r in rows for k in r.keys()})
            key_col = self._pick_identity_key(columns)
            if not key_col:
                continue
            profile: dict[str, dict[str, str]] = {}
            for row in rows:
                key_value = row.get(key_col)
                if key_value is None or not str(key_value).strip():
                    continue
                signature = self._identity_signature(row)
                if signature:
                    profile[str(key_value).strip()] = signature
            if profile:
                profile_by_dataset[dataset_name] = profile

        if len(profile_by_dataset) < 2:
            return []

        dataset_keys = list(profile_by_dataset.keys())
        conflicts = 0
        conflicts_sample: list[dict[str, Any]] = []
        common_keys_checked = 0
        for i in range(len(dataset_keys)):
            left_name = dataset_keys[i]
            for j in range(i + 1, len(dataset_keys)):
                right_name = dataset_keys[j]
                left = profile_by_dataset[left_name]
                right = profile_by_dataset[right_name]
                common = set(left.keys()) & set(right.keys())
                if not common:
                    continue
                for identity_key in common:
                    common_keys_checked += 1
                    l_sig = left[identity_key]
                    r_sig = right[identity_key]
                    mismatch = [k for k in set(l_sig) & set(r_sig) if l_sig.get(k) != r_sig.get(k)]
                    if mismatch:
                        conflicts += 1
                        if len(conflicts_sample) < 25:
                            conflicts_sample.append(
                                {
                                    "identity_key": identity_key,
                                    "left_dataset": left_name,
                                    "right_dataset": right_name,
                                    "mismatched_fields": mismatch,
                                    "left_signature": l_sig,
                                    "right_signature": r_sig,
                                }
                            )

        result = QualityCheckResult(
            check_id=str(uuid4())[:12],
            tenant_id=tenant_id,
            domain_id=domain_id,
            data_product_id=data_product_id,
            run_id=run_id,
            dataset_name="__cross_dataset__",
            check_name="identity_consistency",
            severity=QualitySeverity.ERROR,
            passed=(conflicts == 0),
            metric_value={"conflicts": conflicts, "common_identity_keys_checked": common_keys_checked, "datasets_checked": dataset_keys},
            threshold={"conflicts": 0},
            details={"examples": conflicts_sample},
        )
        return [result]


_quality: QualityService | None = None


def get_quality_service() -> QualityService:
    global _quality
    if _quality is None:
        _quality = QualityService()
    return _quality
