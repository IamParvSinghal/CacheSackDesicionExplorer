"""explain command: load plan + metrics and produce human-readable why report."""

from __future__ import annotations

from pathlib import Path

import click

from src.core.config import AnalysisConfig
from src.core.parser import parse_trace
from src.core.ghost_cache import GhostCache
from src.core.metrics import compute_category_metrics
from src.core.reports import load_policy_plan, ensure_out_dir, write_decision_report_md
from src.core.explainability import generate_decision_report


@click.command("explain")
@click.option("--plan", "plan_path", required=True, type=click.Path(exists=True), help="Path to policy_plan.json")
@click.option("--trace", "trace_path", required=True, type=click.Path(exists=True), help="Path to JSONL trace (for metrics)")
@click.option("--categories", "categories_path", default=None, type=click.Path(exists=True), help="Optional YAML category mapping")
@click.option("--out-dir", "output_dir", default="out", type=click.Path(), help="Output directory")
def explain_cmd(
    plan_path: str,
    trace_path: str,
    categories_path: str | None,
    output_dir: str,
) -> None:
    """Load plan and trace, produce decision_report.md with explanations."""
    ensure_out_dir(output_dir)
    plan = load_policy_plan(plan_path)
    config = AnalysisConfig(trace_path=trace_path, categories_yaml_path=categories_path)
    records = parse_trace(config.trace_path, config.categories_yaml_path)
    if not records:
        click.echo("No records parsed from trace.")
        raise SystemExit(1)
    ghost = GhostCache()
    ghost.feed_trace(records)
    metrics_list = compute_category_metrics(records, ghost)
    metrics_by_cat = {m.category: m for m in metrics_list}
    report_md = generate_decision_report(plan, metrics_by_cat)
    out = Path(output_dir) / "decision_report.md"
    write_decision_report_md(report_md, out)
    click.echo(f"Wrote {out}")
