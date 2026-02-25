"""whatif command: sweep capacity and/or write-cost weights, policy churn, sensitivity plots."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path

import click

from src.core.config import AnalysisConfig
from src.core.parser import parse_trace
from src.core.optimizer import run_optimizer
from src.core.reports import ensure_out_dir, write_whatif_report_md
from src.viz.plots import plot_whatif_capacity, plot_whatif_write_weight


@click.command("whatif")
@click.option("--trace", "trace_path", required=True, type=click.Path(exists=True), help="Path to JSONL trace file")
@click.option("--capacity", default=10000, type=int, help="Base cache capacity")
@click.option("--capacity-sweep", "do_capacity_sweep", is_flag=True, default=True, help="Sweep capacity ±%")
@click.option("--write-weight-sweep", "do_write_sweep", is_flag=True, default=True, help="Sweep write cost weight")
@click.option("--categories", "categories_path", default=None, type=click.Path(exists=True), help="Optional YAML category mapping")
@click.option("--out-dir", "output_dir", default="out", type=click.Path(), help="Output directory")
def whatif_cmd(
    trace_path: str,
    capacity: int,
    do_capacity_sweep: bool,
    do_write_sweep: bool,
    categories_path: str | None,
    output_dir: str,
) -> None:
    """Sweep capacity and/or write-cost weights; output whatif report and plots."""
    ensure_out_dir(output_dir)
    records = parse_trace(trace_path, categories_path)
    if not records:
        click.echo("No records parsed from trace.")
        raise SystemExit(1)
    by_cat: dict[str, list] = defaultdict(list)
    for r in records:
        by_cat[r.category].append(r)

    lines = ["# What-If Report", ""]
    plot_paths = []

    if do_capacity_sweep:
        capacities = [
            int(capacity * 0.5),
            int(capacity * 0.8),
            capacity,
            int(capacity * 1.2),
            int(capacity * 1.5),
        ]
        costs = []
        disk_reads = []
        policy_by_cap = []
        for cap in capacities:
            config = AnalysisConfig(
                trace_path=trace_path,
                capacity_blocks=cap,
                categories_yaml_path=categories_path,
                output_dir=output_dir,
            )
            plan = run_optimizer(by_cat, config)
            costs.append(plan.global_metrics.get("total_cost", 0))
            disk_reads.append(plan.global_metrics.get("total_disk_reads", 0))
            policy_by_cap.append(dict(plan.category_policy))
        # Policy churn: how many categories change policy when capacity changes
        churn_cap = []
        for i in range(1, len(policy_by_cap)):
            n_changed = sum(1 for c in policy_by_cap[i] if policy_by_cap[i].get(c) != policy_by_cap[i - 1].get(c))
            churn_cap.append((capacities[i - 1], capacities[i], n_changed))
        lines.append("## Capacity sweep")
        lines.append("")
        lines.append("| Capacity | Total cost | Disk reads |")
        lines.append("|----------|------------|------------|")
        for cap, c, dr in zip(capacities, costs, disk_reads):
            lines.append(f"| {cap} | {c:.2f} | {dr:.0f} |")
        lines.append("")
        lines.append("**Policy churn (categories that change policy when capacity changes):**")
        for c_lo, c_hi, n in churn_cap:
            lines.append(f"- {c_lo} → {c_hi}: {n} categories changed policy")
        lines.append("")
        plot_paths.extend(
            plot_whatif_capacity(capacities, costs, disk_reads, output_dir)
        )

    if do_write_sweep:
        weights = [0.0, 0.1, 0.2, 0.5, 1.0]
        costs_w = []
        policy_by_weight = []
        for w in weights:
            config = AnalysisConfig(
                trace_path=trace_path,
                capacity_blocks=capacity,
                flash_write_cost_weight=w,
                categories_yaml_path=categories_path,
                output_dir=output_dir,
            )
            plan = run_optimizer(by_cat, config)
            costs_w.append(plan.global_metrics.get("total_cost", 0))
            policy_by_weight.append(dict(plan.category_policy))
        churn_w = []
        for i in range(1, len(policy_by_weight)):
            n_changed = sum(1 for c in policy_by_weight[i] if policy_by_weight[i].get(c) != policy_by_weight[i - 1].get(c))
            churn_w.append((weights[i - 1], weights[i], n_changed))
        lines.append("## Write cost weight sweep")
        lines.append("")
        lines.append("| Write weight | Total cost |")
        lines.append("|--------------|------------|")
        for w, c in zip(weights, costs_w):
            lines.append(f"| {w} | {c:.2f} |")
        lines.append("")
        lines.append("**Policy churn (categories that change policy when write weight changes):**")
        for w_lo, w_hi, n in churn_w:
            lines.append(f"- {w_lo} → {w_hi}: {n} categories changed policy")
        lines.append("")
        plot_paths.extend(
            plot_whatif_write_weight(weights, costs_w, output_dir)
        )

    write_whatif_report_md("\n".join(lines), Path(output_dir) / "whatif_report.md")
    click.echo(f"Wrote {Path(output_dir) / 'whatif_report.md'}")
    for p in plot_paths:
        click.echo(f"Wrote {p}")
