"""Cost model: weighted sum of disk reads, flash writes, cache usage."""

from __future__ import annotations

from .schema import TraceRecord, PolicyResult, POLICY_NAMES
from .ttl_model import evaluate_policy_for_category, estimate_cache_blocks_for_category
from .config import AnalysisConfig


def compute_cost(
    disk_reads: float,
    flash_writes_bytes: float,
    cache_blocks: float,
    disk_weight: float,
    write_weight: float,
    storage_weight: float,
) -> float:
    return (
        disk_weight * disk_reads
        + write_weight * flash_writes_bytes
        + storage_weight * cache_blocks
    )


def evaluate_category_policy_D(
    records: list[TraceRecord],
    category: str,
    policy: str,
    D_ms: int,
    config: AnalysisConfig,
) -> PolicyResult:
    """Evaluate one (category, policy, D); return PolicyResult with cost."""
    sim = evaluate_policy_for_category(
        records, category, policy, D_ms, config.buffer_window_ms
    )
    cache_blocks = estimate_cache_blocks_for_category(records, D_ms, policy)
    cost = compute_cost(
        sim["disk_reads"],
        sim["flash_writes_bytes"],
        float(cache_blocks),
        config.disk_read_cost_weight,
        config.flash_write_cost_weight,
        config.flash_storage_cost_weight,
    )
    return PolicyResult(
        category=category,
        policy=policy,
        D_ms=D_ms,
        estimated_disk_reads=sim["disk_reads"],
        estimated_flash_writes_bytes=sim["flash_writes_bytes"],
        estimated_cache_blocks=float(cache_blocks),
        cost=cost,
    )


def evaluate_all(
    records_by_category: dict[str, list[TraceRecord]],
    D_grid_ms: list[int],
    config: AnalysisConfig,
) -> list[PolicyResult]:
    """Evaluate every (category, policy, D) combination."""
    results: list[PolicyResult] = []
    for category, records in records_by_category.items():
        for policy in POLICY_NAMES:
            for D_ms in D_grid_ms:
                r = evaluate_category_policy_D(
                    records, category, policy, D_ms, config
                )
                results.append(r)
    return results
