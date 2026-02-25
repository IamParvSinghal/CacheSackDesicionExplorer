"""optimize command: run TTL model, evaluate policies, greedy optimization."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path

import click

from src.core.config import AnalysisConfig
from src.core.parser import parse_trace
from src.core.ghost_cache import GhostCache
from src.core.metrics import compute_category_metrics
from src.core.optimizer import run_optimizer
from src.core.stability import compute_stability
from src.core.explainability import generate_decision_report
from src.core.reports import (
    ensure_out_dir,
    write_policy_plan_json,
    write_global_metrics_json,
    write_decision_report_md,
)
from src.viz.plots import plot_policy_distribution


@click.command("optimize")
@click.option("--trace", "trace_path", required=True, type=click.Path(exists=True), help="Path to JSONL trace file")
@click.option("--capacity", default=10000, type=int, help="Cache capacity in blocks")
@click.option("--buffer-window", "buffer_window_ms", default=2000, type=int, help="Buffer cache window (ms)")
@click.option("--disk-weight", "disk_read_cost_weight", default=1.0, type=float, help="Disk read cost weight")
@click.option("--write-weight", "flash_write_cost_weight", default=0.2, type=float, help="Flash write cost weight")
@click.option("--storage-weight", "flash_storage_cost_weight", default=0.0, type=float, help="Flash storage cost weight")
@click.option("--categories", "categories_path", default=None, type=click.Path(exists=True), help="Optional YAML category mapping")
@click.option("--bucket-count", "bucket_count", default=None, type=int, help="Optional: map categories to N buckets (stable hash); show collision rate")
@click.option("--out-dir", "output_dir", default="out", type=click.Path(), help="Output directory")
def optimize_cmd(
    trace_path: str,
    capacity: int,
    buffer_window_ms: int,
    disk_read_cost_weight: float,
    flash_write_cost_weight: float,
    flash_storage_cost_weight: float,
    categories_path: str | None,
    bucket_count: int | None,
    output_dir: str,
) -> None:
    """Run TTL model across D grid, evaluate policies, run greedy optimization."""
    config = AnalysisConfig(
        trace_path=trace_path,
        capacity_blocks=capacity,
        buffer_window_ms=buffer_window_ms,
        disk_read_cost_weight=disk_read_cost_weight,
        flash_write_cost_weight=flash_write_cost_weight,
        flash_storage_cost_weight=flash_storage_cost_weight,
        categories_yaml_path=categories_path,
        bucket_count=bucket_count,
        output_dir=output_dir,
    )
    ensure_out_dir(config.output_dir)
    records = parse_trace(config.trace_path, config.categories_yaml_path)
    if not records:
        click.echo("No records parsed from trace.")
        raise SystemExit(1)
    if config.bucket_count:
        from src.core.categories import apply_category_bucketing
        records, bucket_stats = apply_category_bucketing(records, config.bucket_count)
        click.echo(f"Bucketing: {bucket_stats['n_original_categories']} categories -> {bucket_stats['n_buckets_used']} buckets, collision_rate={bucket_stats['collision_rate']}")
    ghost = GhostCache()
    ghost.feed_trace(records)
    metrics_list = compute_category_metrics(records, ghost)
    metrics_by_cat = {m.category: m for m in metrics_list}
    by_cat: dict[str, list] = defaultdict(list)
    for r in records:
        by_cat[r.category].append(r)
    plan = run_optimizer(by_cat, config)
    stability_per_cat = compute_stability(plan, config, by_cat)
    for cat in plan.per_category_results:
        plan.per_category_results[cat]["stability"] = stability_per_cat.get(cat, {})
    out = Path(config.output_dir)
    write_policy_plan_json(plan, out / "policy_plan.json")
    write_global_metrics_json(plan, out / "global_metrics.json")
    report_md = generate_decision_report(plan, metrics_by_cat)
    write_decision_report_md(report_md, out / "decision_report.md")
    plot_policy_distribution(plan, out / "policy_distribution.png")
    click.echo(f"Wrote {out / 'policy_plan.json'}")
    click.echo(f"Wrote {out / 'global_metrics.json'}")
    click.echo(f"Wrote {out / 'decision_report.md'}")
    click.echo(f"Wrote {out / 'policy_distribution.png'}")
