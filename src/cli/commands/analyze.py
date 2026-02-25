"""analyze command: parse trace, compute category metrics, output CSV + plots."""

from __future__ import annotations

from pathlib import Path

import click

from src.core.config import AnalysisConfig
from src.core.parser import parse_trace
from src.core.ghost_cache import GhostCache
from src.core.metrics import compute_category_metrics
from src.core.reports import ensure_out_dir, write_category_metrics_csv, write_category_summary_md
from src.viz.plots import plot_category_metrics


@click.command("analyze")
@click.option("--trace", "trace_path", required=True, type=click.Path(exists=True), help="Path to JSONL trace file")
@click.option("--categories", "categories_path", default=None, type=click.Path(exists=True), help="Optional YAML category mapping")
@click.option("--bucket-count", "bucket_count", default=None, type=int, help="Optional: map categories to N buckets (stable hash); show collision rate")
@click.option("--out-dir", "output_dir", default="out", type=click.Path(), help="Output directory")
def analyze_cmd(trace_path: str, categories_path: str | None, bucket_count: int | None, output_dir: str) -> None:
    """Parse trace, compute category metrics, output CSV + plots."""
    config = AnalysisConfig(
        trace_path=trace_path,
        output_dir=output_dir,
        categories_yaml_path=categories_path,
        bucket_count=bucket_count,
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
    metrics = compute_category_metrics(records, ghost)
    out = Path(config.output_dir)
    write_category_metrics_csv(metrics, out / "category_metrics.csv")
    write_category_summary_md(metrics, out / "category_summary.md")
    plot_paths = plot_category_metrics(metrics, config.output_dir)
    click.echo(f"Wrote {out / 'category_metrics.csv'}")
    click.echo(f"Wrote {out / 'category_summary.md'}")
    for p in plot_paths:
        click.echo(f"Wrote {p}")
