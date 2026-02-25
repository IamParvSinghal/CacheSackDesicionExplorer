"""Decision stability: ±10% capacity, ±20% write weight, neighboring D."""

from __future__ import annotations

from typing import Any

from .config import AnalysisConfig
from .optimizer import run_optimizer
from .schema import PolicyPlan


def compute_stability(
    plan: PolicyPlan,
    config: AnalysisConfig,
    records_by_category: dict[str, list],
) -> dict[str, dict[str, Any]]:
    """
    For each category, compute stability under:
    - ±10% capacity
    - ±20% write_weight
    - neighboring D (same policy, D_i+1 or D_i-1) having similar cost
    Returns {category: {"label": "Stable"|"Moderate"|"Fragile", ...}}.
    """
    base_cap = config.capacity_blocks
    base_w = config.flash_write_cost_weight
    D_grid = plan.D_grid_ms
    stability: dict[str, dict[str, Any]] = {}

    plan_cap_low = run_optimizer(
        records_by_category,
        AnalysisConfig(
            trace_path=config.trace_path,
            capacity_blocks=max(1, int(base_cap * 0.9)),
            D_grid_ms=config.D_grid_ms,
            buffer_window_ms=config.buffer_window_ms,
            disk_read_cost_weight=config.disk_read_cost_weight,
            flash_write_cost_weight=config.flash_write_cost_weight,
            flash_storage_cost_weight=config.flash_storage_cost_weight,
            categories_yaml_path=config.categories_yaml_path,
            output_dir=config.output_dir,
        ),
    )
    plan_cap_high = run_optimizer(
        records_by_category,
        AnalysisConfig(
            trace_path=config.trace_path,
            capacity_blocks=int(base_cap * 1.1),
            D_grid_ms=config.D_grid_ms,
            buffer_window_ms=config.buffer_window_ms,
            disk_read_cost_weight=config.disk_read_cost_weight,
            flash_write_cost_weight=config.flash_write_cost_weight,
            flash_storage_cost_weight=config.flash_storage_cost_weight,
            categories_yaml_path=config.categories_yaml_path,
            output_dir=config.output_dir,
        ),
    )
    plan_w_low = run_optimizer(
        records_by_category,
        AnalysisConfig(
            trace_path=config.trace_path,
            capacity_blocks=base_cap,
            D_grid_ms=config.D_grid_ms,
            buffer_window_ms=config.buffer_window_ms,
            disk_read_cost_weight=config.disk_read_cost_weight,
            flash_write_cost_weight=max(0.0, base_w * 0.8),
            flash_storage_cost_weight=config.flash_storage_cost_weight,
            categories_yaml_path=config.categories_yaml_path,
            output_dir=config.output_dir,
        ),
    )
    plan_w_high = run_optimizer(
        records_by_category,
        AnalysisConfig(
            trace_path=config.trace_path,
            capacity_blocks=base_cap,
            D_grid_ms=config.D_grid_ms,
            buffer_window_ms=config.buffer_window_ms,
            disk_read_cost_weight=config.disk_read_cost_weight,
            flash_write_cost_weight=base_w * 1.2,
            flash_storage_cost_weight=config.flash_storage_cost_weight,
            categories_yaml_path=config.categories_yaml_path,
            output_dir=config.output_dir,
        ),
    )

    for cat in plan.category_policy:
        chosen_pol = plan.category_policy[cat]
        chosen_D = plan.category_D_ms.get(cat, 0)
        info = plan.per_category_results.get(cat, {})

        changed_cap_low = plan_cap_low.category_policy.get(cat) != chosen_pol or plan_cap_low.category_D_ms.get(cat) != chosen_D
        changed_cap_high = plan_cap_high.category_policy.get(cat) != chosen_pol or plan_cap_high.category_D_ms.get(cat) != chosen_D
        changed_w_low = plan_w_low.category_policy.get(cat) != chosen_pol or plan_w_low.category_D_ms.get(cat) != chosen_D
        changed_w_high = plan_w_high.category_policy.get(cat) != chosen_pol or plan_w_high.category_D_ms.get(cat) != chosen_D

        num_changes = sum([changed_cap_low, changed_cap_high, changed_w_low, changed_w_high])

        close_d_neighbor = False
        try:
            idx = D_grid.index(chosen_D)
            runner_ups = info.get("runner_ups", [])
            cost_chosen = info.get("cost", 0)
            for r in runner_ups:
                if r.get("policy") != chosen_pol:
                    continue
                d_ms = r.get("D_ms")
                if (idx > 0 and d_ms == D_grid[idx - 1]) or (idx < len(D_grid) - 1 and d_ms == D_grid[idx + 1]):
                    if cost_chosen and abs(r.get("cost", 0) - cost_chosen) / cost_chosen < 0.05:
                        close_d_neighbor = True
                        break
        except (ValueError, IndexError):
            pass

        if num_changes == 0 and not close_d_neighbor:
            label = "Stable"
        elif num_changes <= 2 and not close_d_neighbor:
            label = "Moderate"
        else:
            label = "Fragile"

        stability[cat] = {
            "label": label,
            "changed_cap_low": changed_cap_low,
            "changed_cap_high": changed_cap_high,
            "changed_write_low": changed_w_low,
            "changed_write_high": changed_w_high,
            "num_changes": num_changes,
            "close_d_neighbor": close_d_neighbor,
        }

    return stability
