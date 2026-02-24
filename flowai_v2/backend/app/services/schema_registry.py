from __future__ import annotations

from typing import Any


def detect_schema_breaking(previous: dict[str, Any] | None, current: dict[str, Any] | None) -> tuple[bool, dict[str, Any]]:
    prev = previous or {}
    curr = current or {}

    prev_cols = set(prev.keys())
    curr_cols = set(curr.keys())

    removed = sorted(prev_cols - curr_cols)
    added = sorted(curr_cols - prev_cols)
    type_changed = sorted(
        [c for c in prev_cols & curr_cols if str(prev.get(c)) != str(curr.get(c))]
    )

    breaking = bool(removed or type_changed)
    diff = {
        "removed_columns": removed,
        "added_columns": added,
        "type_changed": type_changed,
        "breaking": breaking,
    }
    return breaking, diff
