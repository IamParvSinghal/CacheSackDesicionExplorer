"""Report generation: CSV, JSON, Markdown."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from .schema import CategoryMetrics, PolicyPlan


def ensure_out_dir(path: str | Path) -> Path:
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    return p


def write_category_metrics_csv(metrics: list[CategoryMetrics], out_path: str | Path) -> None:
    """Write out/category_metrics.csv"""
    out = Path(out_path)
    ensure_out_dir(out.parent)
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow([
            "category", "total_requests", "read_count", "write_count", "unique_keys",
            "single_use_pct", "avg_inter_arrival_ms", "median_inter_arrival_ms", "p95_inter_arrival_ms",
        ])
        for m in metrics:
            w.writerow([
                m.category, m.total_requests, m.read_count, m.write_count, m.unique_keys,
                f"{m.single_use_pct:.2f}", f"{m.avg_inter_arrival_ms:.2f}",
                f"{m.median_inter_arrival_ms:.2f}", f"{m.p95_inter_arrival_ms:.2f}",
            ])


def write_category_summary_md(metrics: list[CategoryMetrics], out_path: str | Path) -> None:
    """Write out/category_summary.md"""
    out = Path(out_path)
    ensure_out_dir(out.parent)
    lines = ["# Category Summary", ""]
    for m in metrics:
        lines.append(f"## {m.category}")
        lines.append(f"- Total requests: {m.total_requests}")
        lines.append(f"- Reads: {m.read_count}, Writes: {m.write_count}")
        lines.append(f"- Unique keys: {m.unique_keys}")
        lines.append(f"- Single-use %: {m.single_use_pct:.1f}")
        lines.append(f"- Inter-arrival (avg / median / p95 ms): {m.avg_inter_arrival_ms:.0f} / {m.median_inter_arrival_ms:.0f} / {m.p95_inter_arrival_ms:.0f}")
        lines.append("")
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def write_policy_plan_json(plan: PolicyPlan, out_path: str | Path) -> None:
    """Write out/policy_plan.json (serializable dict)."""
    out = Path(out_path)
    ensure_out_dir(out.parent)
    obj = {
        "capacity_blocks": plan.capacity_blocks,
        "D_grid_ms": plan.D_grid_ms,
        "buffer_window_ms": plan.buffer_window_ms,
        "disk_read_cost_weight": plan.disk_read_cost_weight,
        "flash_write_cost_weight": plan.flash_write_cost_weight,
        "flash_storage_cost_weight": plan.flash_storage_cost_weight,
        "category_policy": plan.category_policy,
        "category_D_ms": plan.category_D_ms,
        "global_metrics": plan.global_metrics,
        "per_category_results": plan.per_category_results,
    }
    with open(out, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2)


def load_policy_plan(path: str | Path) -> PolicyPlan:
    """Load PolicyPlan from JSON."""
    with open(path, "r", encoding="utf-8") as f:
        obj = json.load(f)
    return PolicyPlan(
        capacity_blocks=obj["capacity_blocks"],
        D_grid_ms=obj["D_grid_ms"],
        buffer_window_ms=obj["buffer_window_ms"],
        disk_read_cost_weight=obj["disk_read_cost_weight"],
        flash_write_cost_weight=obj["flash_write_cost_weight"],
        flash_storage_cost_weight=obj["flash_storage_cost_weight"],
        category_policy=obj["category_policy"],
        category_D_ms=obj["category_D_ms"],
        global_metrics=obj.get("global_metrics", {}),
        per_category_results=obj.get("per_category_results", {}),
    )


def write_global_metrics_json(plan: PolicyPlan, out_path: str | Path) -> None:
    """Write out/global_metrics.json"""
    out = Path(out_path)
    ensure_out_dir(out.parent)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(plan.global_metrics, f, indent=2)


def write_decision_report_md(content: str, out_path: str | Path) -> None:
    """Write out/decision_report.md"""
    out = Path(out_path)
    ensure_out_dir(out.parent)
    with open(out, "w", encoding="utf-8") as f:
        f.write(content)


def write_whatif_report_md(content: str, out_path: str | Path) -> None:
    """Write out/whatif_report.md"""
    out = Path(out_path)
    ensure_out_dir(out.parent)
    with open(out, "w", encoding="utf-8") as f:
        f.write(content)
