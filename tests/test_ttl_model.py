"""Tests for TTL hit/miss classification."""

from __future__ import annotations

import pytest

from src.core.schema import TraceRecord
from src.core.ttl_model import (
    _simulate_category,
    evaluate_policy_for_category,
    estimate_cache_blocks_for_category,
)


def test_never_admit_all_miss() -> None:
    records = [
        TraceRecord(0, "k1", "READ", "c", 1),
        TraceRecord(100, "k1", "READ", "c", 1),
    ]
    out = _simulate_category(records, D_ms=50, buffer_window_ms=2000, policy="NeverAdmit")
    assert out["flash_hits"] == 0
    assert out["flash_misses"] == 2
    assert out["unique_admitted"] == 0


def test_admit_on_miss_first_read_admits() -> None:
    records = [
        TraceRecord(0, "k1", "READ", "c", 1),
        TraceRecord(50, "k1", "READ", "c", 1),
    ]
    out = _simulate_category(records, D_ms=100, buffer_window_ms=2000, policy="AdmitOnMiss")
    assert out["flash_misses"] == 1
    assert out["flash_hits"] == 1
    assert out["unique_admitted"] == 1


def test_ttl_eviction_d_gap() -> None:
    records = [
        TraceRecord(0, "k1", "READ", "c", 1),
        TraceRecord(50, "k1", "READ", "c", 1),
        TraceRecord(200, "k1", "READ", "c", 1),
    ]
    out = _simulate_category(records, D_ms=100, buffer_window_ms=2000, policy="AdmitOnMiss")
    assert out["flash_hits"] == 1
    assert out["flash_misses"] == 2


def test_admit_on_second_miss() -> None:
    records = [
        TraceRecord(0, "k1", "READ", "c", 1),
        TraceRecord(5000, "k1", "READ", "c", 1),
        TraceRecord(5100, "k1", "READ", "c", 1),
    ]
    out = _simulate_category(records, D_ms=2000, buffer_window_ms=2000, policy="AdmitOnSecondMiss")
    assert out["unique_admitted"] == 1
    assert out["flash_hits"] >= 1


def test_estimate_cache_blocks_never_admit() -> None:
    records = [
        TraceRecord(0, "k1", "READ", "c", 1),
        TraceRecord(100, "k2", "READ", "c", 1),
    ]
    n = estimate_cache_blocks_for_category(records, D_ms=5000, policy="NeverAdmit")
    assert n == 0
