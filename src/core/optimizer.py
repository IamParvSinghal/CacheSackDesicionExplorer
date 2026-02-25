"""Greedy knapsack optimizer: start all categories at NeverAdmit, upgrade by benefit/weight."""

from __future__ import annotations

from collections import defaultdict
from typing import TYPE_CHECKING

from .schema import PolicyResult, PolicyPlan, POLICY_NAMES
from .config import AnalysisConfig
from .cost_model import evaluate_category_policy_D

if TYPE_CHECKING:
    from .schema import TraceRecord


def run_optimizer(
    records_by_category: dict[str, list],
    config: AnalysisConfig,
) -> PolicyPlan:
    """
    True greedy knapsack: choose exactly one (policy, D) per category under capacity.
    - Start with all categories at NeverAdmit (D = first in grid).
    - Benefit of an option = cost reduction vs NeverAdmit baseline for that category.
    - Weight = cache blocks used by that option.
    - Greedily upgrade: pick the (category, option) with best benefit/weight that fits capacity.
    """
    D_grid = config.D_grid_ms
    capacity = config.capacity_blocks
    if not D_grid:
        D_grid = [1000]

    # Build all (category, policy, D) results
    all_results: list[PolicyResult] = []
    for category, records in records_by_category.items():
        for policy in POLICY_NAMES:
            for D_ms in D_grid:
                r = evaluate_category_policy_D(records, category, policy, D_ms, config)
                all_results.append(r)

    by_cat: dict[str, list[PolicyResult]] = defaultdict(list)
    for r in all_results:
        by_cat[r.category].append(r)

    # Baseline: NeverAdmit with D_grid[0] for each category
    baseline_per_cat: dict[str, PolicyResult] = {}
    for cat, results in by_cat.items():
        never_admit = [r for r in results if r.policy == "NeverAdmit"]
        baseline_per_cat[cat] = min(never_admit, key=lambda x: x.D_ms) if never_admit else results[0]

    # Current assignment: start with baseline (NeverAdmit)
    current: dict[str, PolicyResult] = {cat: baseline_per_cat[cat] for cat in by_cat}
    total_blocks = sum(r.estimated_cache_blocks for r in current.values())
    total_cost = sum(r.cost for r in current.values())

    # Greedily upgrade: (category, new_option) with best benefit/weight that fits
    while True:
        best_ratio = -1.0
        best_cat: str | None = None
        best_option: PolicyResult | None = None

        for cat, cur_res in current.items():
            baseline_cost = baseline_per_cat[cat].cost
            for r in by_cat[cat]:
                if (r.policy, r.D_ms) == (cur_res.policy, cur_res.D_ms):
                    continue
                delta_benefit = cur_res.cost - r.cost  # positive = cost goes down
                delta_weight = r.estimated_cache_blocks - cur_res.estimated_cache_blocks  # positive = more blocks
                if delta_benefit <= 0 or delta_weight <= 0:
                    continue
                if total_blocks + delta_weight > capacity:
                    continue
                ratio = delta_benefit / delta_weight
                if ratio > best_ratio:
                    best_ratio = ratio
                    best_cat = cat
                    best_option = r

        if best_cat is None or best_option is None:
            break

        old = current[best_cat]
        total_blocks += best_option.estimated_cache_blocks - old.estimated_cache_blocks
        total_cost += best_option.cost - old.cost
        current[best_cat] = best_option

    category_policy = {cat: r.policy for cat, r in current.items()}
    category_D_ms = {cat: r.D_ms for cat, r in current.items()}

    total_disk_reads = sum(r.estimated_disk_reads for r in current.values())
    total_flash_writes = sum(r.estimated_flash_writes_bytes for r in current.values())

    per_category_results = {}
    for cat, r in current.items():
        all_for_cat = by_cat[cat]
        runners = sorted(
            [x for x in all_for_cat if (x.policy, x.D_ms) != (r.policy, r.D_ms)],
            key=lambda x: x.cost,
        )
        per_category_results[cat] = {
            "chosen_policy": r.policy,
            "chosen_D_ms": r.D_ms,
            "cost": r.cost,
            "disk_reads": r.estimated_disk_reads,
            "flash_writes_bytes": r.estimated_flash_writes_bytes,
            "cache_blocks": r.estimated_cache_blocks,
            "runner_ups": [
                {
                    "policy": x.policy,
                    "D_ms": x.D_ms,
                    "cost": x.cost,
                    "disk_reads": x.estimated_disk_reads,
                    "flash_writes_bytes": x.estimated_flash_writes_bytes,
                }
                for x in runners[:10]
            ],
        }

    return PolicyPlan(
        capacity_blocks=capacity,
        D_grid_ms=D_grid,
        buffer_window_ms=config.buffer_window_ms,
        disk_read_cost_weight=config.disk_read_cost_weight,
        flash_write_cost_weight=config.flash_write_cost_weight,
        flash_storage_cost_weight=config.flash_storage_cost_weight,
        category_policy=category_policy,
        category_D_ms=category_D_ms,
        global_metrics={
            "total_disk_reads": total_disk_reads,
            "total_flash_writes_bytes": total_flash_writes,
            "total_cache_blocks": total_blocks,
            "total_cost": total_cost,
        },
        per_category_results=per_category_results,
    )
