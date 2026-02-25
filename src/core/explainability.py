"""Explainability: why was this policy chosen, runner-ups, fragility."""

from __future__ import annotations

from typing import Any

from .schema import PolicyPlan, POLICY_NAMES
from .metrics import CategoryMetrics


def _policy_descriptions() -> dict[str, str]:
    return {
        "NeverAdmit": "Never admit blocks to flash; suitable for scan-like or one-hit workloads.",
        "AdmitOnSecondMiss": "LARC-style: admit only after a second miss; reduces flash writes for one-timers.",
        "AdmitOnMiss": "Admit on first read miss; good when reuse is common within retention D.",
        "AdmitOnWrite": "Admit on write; aggressive, increases flash writes.",
    }


def explain_category(
    category: str,
    plan: PolicyPlan,
    metrics: CategoryMetrics | None,
) -> dict[str, Any]:
    """
    Produce explanation for one category: chosen policy, why, key metrics, runner-ups, fragility.
    """
    info = plan.per_category_results.get(category)
    if not info:
        return {
            "category": category,
            "chosen_policy": "—",
            "rationale": "No optimization result for this category.",
            "key_metrics": {},
            "runner_ups": [],
            "fragility_score": 0.0,
        }

    chosen = info["chosen_policy"]
    chosen_D = info["chosen_D_ms"]
    cost = info["cost"]
    runners = info.get("runner_ups", [])

    # Build rationale (2–4 sentences)
    policy_desc = _policy_descriptions().get(chosen, chosen)
    rationale_parts = [f"The optimizer chose **{chosen}** (D={chosen_D}ms) for category '{category}'. {policy_desc}"]

    if metrics:
        if metrics.single_use_pct > 50:
            rationale_parts.append(
                f"High single-use rate ({metrics.single_use_pct:.1f}%) favors policies that avoid admitting one-timers."
            )
        if metrics.write_count and metrics.total_requests:
            write_pct = 100 * metrics.write_count / metrics.total_requests
            if write_pct > 20:
                rationale_parts.append(
                    f"Writes are significant ({write_pct:.1f}% of requests); AdmitOnWrite would increase flash wear."
                )
        if metrics.avg_inter_arrival_ms > chosen_D and metrics.avg_inter_arrival_ms > 0:
            rationale_parts.append(
                f"Average inter-arrival ({metrics.avg_inter_arrival_ms:.0f}ms) is above chosen D ({chosen_D}ms); many reuses fall outside retention."
            )

    if runners:
        next_best = runners[0]
        rationale_parts.append(
            f"The next-best option was {next_best['policy']} (D={next_best['D_ms']}ms) with cost {next_best['cost']:.2f} vs chosen {cost:.2f}."
        )

    key_metrics = {}
    if metrics:
        key_metrics = {
            "single_use_pct": round(metrics.single_use_pct, 2),
            "avg_inter_arrival_ms": round(metrics.avg_inter_arrival_ms, 2),
            "median_inter_arrival_ms": round(metrics.median_inter_arrival_ms, 2),
            "p95_inter_arrival_ms": round(metrics.p95_inter_arrival_ms, 2),
            "read_count": metrics.read_count,
            "write_count": metrics.write_count,
            "unique_keys": metrics.unique_keys,
        }

    # Fragility: would choice change if capacity ±10% or write weight change?
    # We don't re-run optimizer here; use a heuristic: small cost gap to runner-up => fragile
    fragility = 0.0
    if runners:
        cost_gap = runners[0]["cost"] - cost
        if cost_gap <= 0:
            fragility = 1.0
        else:
            # Larger gap => less fragile
            import math
            fragility = max(0, 1.0 - min(1.0, cost_gap / (abs(cost) + 1e-6) * 2))

    return {
        "category": category,
        "chosen_policy": chosen,
        "chosen_D_ms": chosen_D,
        "cost": cost,
        "rationale": " ".join(rationale_parts),
        "key_metrics": key_metrics,
        "runner_ups": runners,
        "fragility_score": round(fragility, 2),
        "stability": info.get("stability", {}),
        "why_not": _build_why_not(info),
    }


def _build_why_not(info: dict[str, Any]) -> dict[str, str]:
    """For each alternative policy, one sentence: why not that policy?"""
    chosen = info.get("chosen_policy")
    chosen_dr = info.get("disk_reads", 0)
    chosen_fw = info.get("flash_writes_bytes", 0)
    runners = info.get("runner_ups", [])
    why_not = {}
    for pol in ("NeverAdmit", "AdmitOnSecondMiss", "AdmitOnMiss", "AdmitOnWrite"):
        if pol == chosen:
            continue
        opts = [r for r in runners if r.get("policy") == pol]
        if not opts:
            why_not[pol] = "Not among top alternatives by cost."
            continue
        best = min(opts, key=lambda x: x.get("cost", float("inf")))
        dr = best.get("disk_reads", 0)
        fw = best.get("flash_writes_bytes", 0)
        delta_fw = fw - chosen_fw
        delta_dr_saved = chosen_dr - dr
        if delta_fw > 0 and delta_dr_saved <= 0:
            why_not[pol] = f"Would add {delta_fw:.0f} flash writes for no disk read reduction (or fewer reads avoided)."
        elif delta_fw > 0 and delta_dr_saved > 0:
            why_not[pol] = f"Would add {delta_fw:.0f} flash writes for only {delta_dr_saved:.0f} disk reads avoided."
        elif delta_dr_saved > 0:
            why_not[pol] = f"Would save {delta_dr_saved:.0f} disk reads but at higher total cost (see runner-ups)."
        else:
            why_not[pol] = f"Higher cost for similar or worse disk reads and flash writes."
    return why_not


def generate_decision_report(
    plan: PolicyPlan,
    metrics_by_category: dict[str, CategoryMetrics],
) -> str:
    """Full decision report markdown with explainability for every category."""
    lines = [
        "# CacheSack Decision Report",
        "",
        "## Global settings",
        f"- Capacity (blocks): {plan.capacity_blocks}",
        f"- D grid (ms): {plan.D_grid_ms}",
        f"- Buffer window (ms): {plan.buffer_window_ms}",
        f"- Weights: disk_read={plan.disk_read_cost_weight}, flash_write={plan.flash_write_cost_weight}, storage={plan.flash_storage_cost_weight}",
        "",
        "## Global metrics",
        ""
    ]
    for k, v in plan.global_metrics.items():
        lines.append(f"- {k}: {v}")
    lines.extend(["", "## Policy distribution", ""])
    for cat, pol in plan.category_policy.items():
        D = plan.category_D_ms.get(cat, 0)
        lines.append(f"- **{cat}**: {pol} (D={D}ms)")

    # Top cost drivers: top 10 by disk reads, flash writes, cost
    lines.extend(["", "---", "", "## Top cost drivers", ""])
    cats_sorted_dr = sorted(
        plan.per_category_results.items(),
        key=lambda x: x[1].get("disk_reads", 0),
        reverse=True,
    )[:10]
    lines.append("**Top 10 categories by disk reads:**")
    for cat, info in cats_sorted_dr:
        lines.append(f"- {cat}: {info.get('disk_reads', 0):.0f}")
    lines.append("")
    cats_sorted_fw = sorted(
        plan.per_category_results.items(),
        key=lambda x: x[1].get("flash_writes_bytes", 0),
        reverse=True,
    )[:10]
    lines.append("**Top 10 categories by flash writes (bytes):**")
    for cat, info in cats_sorted_fw:
        lines.append(f"- {cat}: {info.get('flash_writes_bytes', 0):.0f}")
    lines.append("")
    cats_sorted_cost = sorted(
        plan.per_category_results.items(),
        key=lambda x: x[1].get("cost", 0),
        reverse=True,
    )[:10]
    lines.append("**Top 10 categories by cost contribution:**")
    for cat, info in cats_sorted_cost:
        lines.append(f"- {cat}: {info.get('cost', 0):.2f}")
    lines.extend(["", "---", "", "## Per-category explanations", ""])

    for cat in plan.category_policy:
        metrics = metrics_by_category.get(cat)
        ex = explain_category(cat, plan, metrics)
        lines.append(f"### {ex['category']}")
        lines.append("")
        lines.append(f"**Chosen policy:** {ex['chosen_policy']} (D={ex.get('chosen_D_ms', '—')}ms)")
        stab = ex.get("stability", {})
        if stab:
            lines.append(f"**Decision stability:** {stab.get('label', '—')} (under ±10% capacity, ±20% write weight, neighboring D)")
        lines.append("")
        lines.append("**Why:** " + ex["rationale"])
        lines.append("")
        lines.append("**Key metrics:**")
        for k, v in ex["key_metrics"].items():
            lines.append(f"- {k}: {v}")
        lines.append("")
        lines.append("**Runner-up policies:**")
        for r in ex["runner_ups"]:
            extra = ""
            if "disk_reads" in r and "flash_writes_bytes" in r:
                extra = f" — disk_reads={r['disk_reads']:.0f}, flash_writes={r['flash_writes_bytes']:.0f}"
            lines.append(f"- {r['policy']} (D={r['D_ms']}ms): cost={r['cost']:.2f}{extra}")
        lines.append("")
        why_not = ex.get("why_not", {})
        if why_not:
            lines.append("**Why not (other policies)?**")
            for pol, txt in why_not.items():
                lines.append(f"- **{pol}:** {txt}")
            lines.append("")
        lines.append(f"**Fragility score:** {ex['fragility_score']} (1 = choice is fragile to capacity/weight changes)")
        lines.append("")

    return "\n".join(lines)
