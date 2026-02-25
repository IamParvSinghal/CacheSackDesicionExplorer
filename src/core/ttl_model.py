"""TTL-based hit/miss and admission simulation per policy."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from .schema import TraceRecord, POLICY_NAMES

# Sentinel for "no previous access"
_NO_PREV = -1


def _simulate_category(
    records: list[TraceRecord],
    D_ms: int,
    buffer_window_ms: int,
    policy: str,
) -> dict[str, Any]:
    """
    Simulate one category with one policy and one D.
    Records must be sorted by ts.
    Returns dict with: flash_hits, flash_misses, disk_reads, flash_writes_bytes, unique_admitted.
    """
    if not records:
        return {
            "flash_hits": 0,
            "flash_misses": 0,
            "disk_reads": 0,
            "flash_writes_bytes": 0,
            "unique_admitted": 0,
        }
    # Sort by ts
    recs = sorted(records, key=lambda r: (r.ts, r.key))
    last_ts: dict[str | int, int] = {}
    in_flash: dict[str | int, bool] = {}
    last_flash_ts: dict[str | int, int] = {}
    miss_count: dict[str | int, int] = defaultdict(int)

    flash_hits = 0
    flash_misses = 0
    disk_reads = 0
    flash_writes_bytes = 0
    admitted_keys: set[str | int] = set()

    for r in recs:
        key, ts, op, size = r.key, r.ts, r.op, r.size
        is_first_access = key not in last_ts
        d_ms = (ts - last_ts[key]) if key in last_ts else 999_999_999
        last_ts[key] = ts

        flash_hit = False
        if key in in_flash and in_flash[key]:
            if d_ms <= D_ms:
                flash_hit = True
                last_flash_ts[key] = ts
            else:
                in_flash[key] = False

        if not flash_hit:
            flash_misses += 1
            # Admission
            admit = False
            if policy == "NeverAdmit":
                pass
            elif policy == "AdmitOnMiss":
                if op == "READ":
                    admit = True
            elif policy == "AdmitOnSecondMiss":
                miss_count[key] += 1
                if miss_count[key] >= 2:
                    admit = True
            elif policy == "AdmitOnWrite":
                if op == "WRITE":
                    admit = True
            if admit:
                in_flash[key] = True
                last_flash_ts[key] = ts
                flash_writes_bytes += size
                admitted_keys.add(key)

        if flash_hit:
            flash_hits += 1

        # Disk read: only when BOTH flash miss AND buffer miss (Section 6.4).
        # Flash hit -> no disk read. Flash miss + buffer hit (d <= B) -> no disk read.
        # Buffer hit = (not first access) and (d_ms <= buffer_window_ms).
        buffer_hit = (not is_first_access) and (d_ms <= buffer_window_ms)
        if not flash_hit and not buffer_hit:
            disk_reads += 1

    return {
        "flash_hits": flash_hits,
        "flash_misses": flash_misses,
        "disk_reads": disk_reads,
        "flash_writes_bytes": flash_writes_bytes,
        "unique_admitted": len(admitted_keys),
    }


def evaluate_policy_for_category(
    records: list[TraceRecord],
    category: str,
    policy: str,
    D_ms: int,
    buffer_window_ms: int,
) -> dict[str, Any]:
    """Run TTL simulation for one category, one policy, one D. Returns metrics dict."""
    return _simulate_category(records, D_ms, buffer_window_ms, policy)


def estimate_cache_blocks_for_category(
    records: list[TraceRecord],
    D_ms: int,
    policy: str,
) -> int:
    """
    Estimate cache usage (blocks) for this category under policy and D.
    Proxy: number of unique keys that would be admitted and still "in cache" at end of trace.
    We approximate by running simulation and counting unique_admitted (simplified).
    """
    if not records:
        return 0
    recs = sorted(records, key=lambda r: (r.ts, r.key))
    last_ts: dict[str | int, int] = {}
    in_flash: dict[str | int, bool] = {}
    miss_count: dict[str | int, int] = defaultdict(int)
    T_end = max(r.ts for r in recs)

    for r in recs:
        key, ts, op = r.key, r.ts, r.op
        d_ms = (ts - last_ts[key]) if key in last_ts else 999_999_999
        last_ts[key] = ts

        if key in in_flash and in_flash[key]:
            if d_ms > D_ms:
                in_flash[key] = False
        else:
            admit = False
            if policy == "NeverAdmit":
                pass
            elif policy == "AdmitOnMiss":
                if op == "READ":
                    admit = True
            elif policy == "AdmitOnSecondMiss":
                miss_count[key] += 1
                if miss_count[key] >= 2:
                    admit = True
            elif policy == "AdmitOnWrite":
                if op == "WRITE":
                    admit = True
            if admit:
                in_flash[key] = True

    # Count keys still in flash at end (retention <= D from last access)
    count = 0
    for key in in_flash:
        if in_flash[key] and key in last_ts:
            if (T_end - last_ts[key]) <= D_ms:
                count += 1
    return count
