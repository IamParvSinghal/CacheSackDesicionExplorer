"""Per-category metrics from trace and ghost cache."""

from __future__ import annotations

import math
from collections import defaultdict

from .schema import TraceRecord, CategoryMetrics
from .ghost_cache import GhostCache


def compute_inter_arrival_list(records: list[TraceRecord], ghost: GhostCache) -> list[int]:
    """Return list of inter-arrival times (ms) for keys with at least 2 accesses."""
    sorted_recs = sorted(records, key=lambda r: (r.ts, r.key))
    last_ts: dict[str | int, int] = {}
    out: list[int] = []
    for r in sorted_recs:
        if r.key in last_ts:
            out.append(r.ts - last_ts[r.key])
        last_ts[r.key] = r.ts
    return out


def compute_category_metrics(
    records: list[TraceRecord],
    ghost: GhostCache,
) -> list[CategoryMetrics]:
    """Compute metrics per category. Group records by category first."""
    by_cat: dict[str, list[TraceRecord]] = defaultdict(list)
    for r in records:
        by_cat[r.category].append(r)

    result: list[CategoryMetrics] = []
    for category, recs in by_cat.items():
        total = len(recs)
        read_count = sum(1 for r in recs if r.op == "READ")
        write_count = sum(1 for r in recs if r.op == "WRITE")
        unique_keys = len({r.key for r in recs})
        single_use = sum(1 for r in recs if ghost.access_count(r.key) == 1)
        single_use_pct = (single_use / total * 100.0) if total else 0.0

        inter_arrivals = compute_inter_arrival_list(recs, ghost)
        if not inter_arrivals:
            avg_ia = 0.0
            median_ia = 0.0
            p95_ia = 0.0
        else:
            sorted_ia = sorted(inter_arrivals)
            n = len(sorted_ia)
            avg_ia = sum(sorted_ia) / n
            median_ia = sorted_ia[n // 2] if n else 0
            p95_ia = sorted_ia[int(math.ceil(0.95 * n)) - 1] if n else 0

        result.append(
            CategoryMetrics(
                category=category,
                total_requests=total,
                read_count=read_count,
                write_count=write_count,
                unique_keys=unique_keys,
                single_use_pct=single_use_pct,
                avg_inter_arrival_ms=avg_ia,
                median_inter_arrival_ms=median_ia,
                p95_inter_arrival_ms=p95_ia,
            )
        )
    return result
