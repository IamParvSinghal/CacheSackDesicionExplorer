"""Plotting: category metrics, policy distribution, what-if sweeps."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..core.schema import CategoryMetrics, PolicyPlan


def _ensure_plots_dir(out_dir: str | Path) -> Path:
    p = Path(out_dir) / "plots"
    p.mkdir(parents=True, exist_ok=True)
    return p


def plot_category_metrics(metrics: list[CategoryMetrics], out_dir: str | Path) -> list[str]:
    """Bar charts for category metrics. Returns list of saved paths."""
    plots_dir = _ensure_plots_dir(out_dir)
    paths = []
    cats = [m.category for m in metrics]

    fig, axes = plt.subplots(2, 2, figsize=(10, 8))
    ax = axes[0, 0]
    ax.bar(cats, [m.total_requests for m in metrics], color="steelblue")
    ax.set_title("Total requests")
    ax.tick_params(axis="x", rotation=45)

    ax = axes[0, 1]
    ax.bar(cats, [m.single_use_pct for m in metrics], color="coral")
    ax.set_title("Single-use %")
    ax.tick_params(axis="x", rotation=45)

    ax = axes[1, 0]
    ax.bar(cats, [m.avg_inter_arrival_ms for m in metrics], color="seagreen")
    ax.set_title("Avg inter-arrival (ms)")
    ax.tick_params(axis="x", rotation=45)

    ax = axes[1, 1]
    ax.bar(cats, [m.unique_keys for m in metrics], color="mediumpurple")
    ax.set_title("Unique keys")
    ax.tick_params(axis="x", rotation=45)

    plt.tight_layout()
    p = plots_dir / "category_metrics.png"
    plt.savefig(p, dpi=100, bbox_inches="tight")
    plt.close()
    paths.append(str(p))
    return paths


def plot_policy_distribution(plan: PolicyPlan, out_path: str | Path) -> str:
    """Policy distribution chart (categories vs policy) like the paper."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cats = list(plan.category_policy.keys())
    policies = list(plan.category_policy.values())
    colors = {"NeverAdmit": "#2ecc71", "AdmitOnSecondMiss": "#3498db", "AdmitOnMiss": "#9b59b6", "AdmitOnWrite": "#e74c3c"}
    fig, ax = plt.subplots(figsize=(10, 5))
    y_pos = range(len(cats))
    bar_colors = [colors.get(p, "gray") for p in policies]
    ax.barh(y_pos, [1] * len(cats), color=bar_colors)
    ax.set_yticks(y_pos)
    ax.set_yticklabels(cats)
    ax.set_xlim(0, 1.2)
    ax.set_xlabel("Policy")
    ax.set_title("Policy distribution (suggested by optimizer)")
    for i, (c, p) in enumerate(zip(cats, policies)):
        D = plan.category_D_ms.get(c, 0)
        ax.text(1.02, i, f"{p} (D={D}ms)", va="center", fontsize=9)
    plt.tight_layout()
    plt.savefig(out_path, dpi=100, bbox_inches="tight")
    plt.close()
    return str(out_path)


def plot_whatif_capacity(
    capacity_values: list[int | float],
    total_cost_by_capacity: list[float],
    disk_reads_by_capacity: list[float],
    out_dir: str | Path,
) -> list[str]:
    """What-if: cost and disk reads vs capacity."""
    plots_dir = _ensure_plots_dir(out_dir)
    paths = []
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10, 4))
    ax1.plot(capacity_values, total_cost_by_capacity, "o-", color="steelblue")
    ax1.set_xlabel("Capacity (blocks)")
    ax1.set_ylabel("Total cost")
    ax1.set_title("Cost vs capacity")
    ax2.plot(capacity_values, disk_reads_by_capacity, "s-", color="coral")
    ax2.set_xlabel("Capacity (blocks)")
    ax2.set_ylabel("Disk reads")
    ax2.set_title("Disk reads vs capacity")
    plt.tight_layout()
    p = plots_dir / "whatif_capacity.png"
    plt.savefig(p, dpi=100, bbox_inches="tight")
    plt.close()
    paths.append(str(p))
    return paths


def plot_whatif_write_weight(
    weight_values: list[float],
    total_cost_by_weight: list[float],
    out_dir: str | Path,
) -> list[str]:
    """What-if: cost vs write weight."""
    plots_dir = _ensure_plots_dir(out_dir)
    paths = []
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.plot(weight_values, total_cost_by_weight, "o-", color="green")
    ax.set_xlabel("Flash write cost weight")
    ax.set_ylabel("Total cost")
    ax.set_title("Cost vs write weight")
    plt.tight_layout()
    p = plots_dir / "whatif_write_weight.png"
    plt.savefig(p, dpi=100, bbox_inches="tight")
    plt.close()
    paths.append(str(p))
    return paths


def plot_sensitivity_D(
    category: str,
    D_values: list[int],
    costs_by_policy: dict[str, list[float]],
    chosen_policy: str,
    chosen_D: int,
    out_path: str | Path,
) -> str:
    """Sensitivity: cost vs D for each policy (for explainability 'Why' tab)."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(8, 4))
    for policy, costs in costs_by_policy.items():
        style = "o-" if policy == chosen_policy else "x--"
        ax.plot(D_values, costs, style, label=policy, alpha=0.9)
    ax.axvline(x=chosen_D, color="gray", linestyle=":", alpha=0.7)
    ax.set_xlabel("Retention D (ms)")
    ax.set_ylabel("Cost")
    ax.set_title(f"Sensitivity to D — {category}")
    ax.legend()
    if D_values and max(D_values) > 10 * min(D_values):
        ax.set_xscale("symlog")
    plt.tight_layout()
    plt.savefig(out_path, dpi=100, bbox_inches="tight")
    plt.close()
    return str(out_path)
