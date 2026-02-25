"""Category derivation and mapping (from YAML or key-based rules)."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:
    yaml = None


def load_category_rules(path: str | Path | None) -> dict[str, Any]:
    """Load optional category mapping from YAML. Returns empty dict if not found or invalid."""
    if not path:
        return {}
    p = Path(path)
    if not p.exists():
        return {}
    if yaml is None:
        return {}
    try:
        with open(p, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        if isinstance(data, dict):
            return data
        return {}
    except Exception:
        return {}


def derive_category(
    key: str | int,
    explicit_category: str | None,
    rules: dict[str, Any],
) -> str:
    """
    Derive category for a trace record.
    If explicit_category is non-empty, use it.
    Else apply rules: prefix patterns or default.
    """
    if explicit_category and str(explicit_category).strip():
        return str(explicit_category).strip()
    key_str = str(key)
    # rules may have: prefix_map: { "prefix1": "cat1", ... } or similar
    prefix_map = rules.get("prefix_map") or rules.get("prefixes") or {}
    if isinstance(prefix_map, dict):
        for prefix, cat in prefix_map.items():
            if key_str.startswith(str(prefix)):
                return str(cat)
    # list of { pattern: regex, category: name }
    for rule in rules.get("rules", []):
        if isinstance(rule, dict):
            pat = rule.get("pattern") or rule.get("prefix")
            if pat and key_str.startswith(str(pat)):
                return str(rule.get("category", "default"))
    return rules.get("default_category", "default")


def bucket_category(category: str, bucket_count: int) -> int:
    """Stable hash: category -> bucket index in [0, bucket_count-1]."""
    h = hashlib.sha256(category.encode("utf-8")).hexdigest()
    return int(h[:16], 16) % bucket_count


def apply_category_bucketing(records: list, bucket_count: int) -> tuple[list, dict[str, Any]]:
    """
    Map each record's category to bucket_<id> using stable hash (production-style scaling).
    Returns (records_with_updated_category, stats) with collision_rate, n_buckets_used, etc.
    """
    from .schema import TraceRecord

    orig_to_bucket: dict[str, int] = {}
    for r in records:
        if r.category not in orig_to_bucket:
            orig_to_bucket[r.category] = bucket_category(r.category, bucket_count)
    bucket_to_orig: dict[int, list[str]] = {}
    for cat, bid in orig_to_bucket.items():
        bucket_to_orig.setdefault(bid, []).append(cat)
    n_buckets_with_collisions = sum(1 for cats in bucket_to_orig.values() if len(cats) > 1)
    n_original = len(orig_to_bucket)
    n_buckets_used = len(bucket_to_orig)
    collision_rate = n_buckets_with_collisions / bucket_count if bucket_count else 0.0

    new_records = []
    for r in records:
        bid = orig_to_bucket[r.category]
        new_records.append(
            TraceRecord(ts=r.ts, key=r.key, op=r.op, category=f"bucket_{bid}", size=r.size)
        )
    stats = {
        "bucket_count": bucket_count,
        "n_original_categories": n_original,
        "n_buckets_used": n_buckets_used,
        "n_buckets_with_collisions": n_buckets_with_collisions,
        "collision_rate": round(collision_rate, 4),
    }
    return new_records, stats
