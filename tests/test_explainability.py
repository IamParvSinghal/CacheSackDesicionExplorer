"""Tests for explainability: required fields and rationale."""

from __future__ import annotations

import pytest

from src.core.schema import PolicyPlan, CategoryMetrics
from src.core.explainability import explain_category, generate_decision_report


def test_explain_category_required_fields() -> None:
    plan = PolicyPlan(
        capacity_blocks=10_000,
        D_grid_ms=[1000, 5000],
        buffer_window_ms=2000,
        disk_read_cost_weight=1.0,
        flash_write_cost_weight=0.2,
        flash_storage_cost_weight=0.0,
        category_policy={"hot": "AdmitOnMiss"},
        category_D_ms={"hot": 5000},
        per_category_results={
            "hot": {
                "chosen_policy": "AdmitOnMiss",
                "chosen_D_ms": 5000,
                "cost": 10.5,
                "runner_ups": [
                    {"policy": "AdmitOnSecondMiss", "D_ms": 5000, "cost": 12.0},
                ],
            },
        },
    )
    metrics = CategoryMetrics(
        category="hot",
        total_requests=100,
        read_count=80,
        write_count=20,
        unique_keys=10,
        single_use_pct=30.0,
        avg_inter_arrival_ms=2000.0,
        median_inter_arrival_ms=1500.0,
        p95_inter_arrival_ms=5000.0,
    )
    ex = explain_category("hot", plan, metrics)
    assert "category" in ex
    assert ex["category"] == "hot"
    assert "chosen_policy" in ex
    assert ex["chosen_policy"] == "AdmitOnMiss"
    assert "rationale" in ex
    assert "why" in ex["rationale"].lower() or "admit" in ex["rationale"].lower() or "policy" in ex["rationale"].lower()
    assert "key_metrics" in ex
    assert "runner_ups" in ex
    assert "fragility_score" in ex
    assert 0 <= ex["fragility_score"] <= 1


def test_explainability_mentions_rationale() -> None:
    plan = PolicyPlan(
        capacity_blocks=10_000,
        D_grid_ms=[1000],
        buffer_window_ms=2000,
        disk_read_cost_weight=1.0,
        flash_write_cost_weight=0.2,
        flash_storage_cost_weight=0.0,
        category_policy={"c1": "NeverAdmit"},
        category_D_ms={"c1": 1000},
        per_category_results={
            "c1": {
                "chosen_policy": "NeverAdmit",
                "chosen_D_ms": 1000,
                "cost": 5.0,
                "runner_ups": [],
            },
        },
    )
    report = generate_decision_report(plan, {"c1": None})
    assert "NeverAdmit" in report
    assert "c1" in report
    assert "rationale" in report.lower() or "why" in report.lower() or "chosen" in report.lower()
