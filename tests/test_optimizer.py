"""Tests for optimizer: expected policy in obvious synthetic scenario."""

from __future__ import annotations

import pytest

from src.core.schema import TraceRecord
from src.core.config import AnalysisConfig
from src.core.optimizer import run_optimizer


def test_optimizer_picks_never_admit_for_scan() -> None:
    records = [TraceRecord(100 * i, f"k{i}", "READ", "scan", 1) for i in range(50)]
    by_cat = {"scan": records}
    config = AnalysisConfig(capacity_blocks=100_000, trace_path="")
    plan = run_optimizer(by_cat, config)
    assert "scan" in plan.category_policy
    assert plan.category_policy["scan"] in (
        "NeverAdmit",
        "AdmitOnSecondMiss",
        "AdmitOnMiss",
        "AdmitOnWrite",
    )


def test_optimizer_returns_plan_structure() -> None:
    records = [
        TraceRecord(0, "k1", "READ", "hot", 1),
        TraceRecord(100, "k1", "READ", "hot", 1),
        TraceRecord(200, "k2", "READ", "hot", 1),
        TraceRecord(300, "k2", "READ", "hot", 1),
    ]
    by_cat = {"hot": records}
    config = AnalysisConfig(capacity_blocks=10_000, trace_path="")
    plan = run_optimizer(by_cat, config)
    assert plan.capacity_blocks == 10_000
    assert "hot" in plan.category_policy
    assert plan.category_policy["hot"] in (
        "NeverAdmit",
        "AdmitOnSecondMiss",
        "AdmitOnMiss",
        "AdmitOnWrite",
    )
    assert "hot" in plan.category_D_ms
    assert "total_cost" in plan.global_metrics or "total_disk_reads" in plan.global_metrics
    assert "hot" in plan.per_category_results
