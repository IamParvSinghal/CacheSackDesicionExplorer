"""Data schemas and types for trace and policy representation."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

# Admission policy names (must match exactly per spec)
POLICY_NAMES = (
    "NeverAdmit",
    "AdmitOnSecondMiss",
    "AdmitOnMiss",
    "AdmitOnWrite",
)


@dataclass
class TraceRecord:
    """Single trace record (one line of JSONL).
    ts is always in MILLISECONDS (ms). Do not use seconds.
    """
    ts: int  # milliseconds
    key: str | int
    op: str  # "READ" | "WRITE"
    category: str
    size: int = 1

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "TraceRecord":
        return cls(
            ts=int(d["ts"]),
            key=d["key"] if isinstance(d["key"], int) else str(d["key"]),
            op=str(d.get("op", "READ")).upper(),
            category=str(d.get("category", "default")),
            size=int(d.get("size", 1)),
        )


@dataclass
class CategoryMetrics:
    """Per-category computed metrics."""
    category: str
    total_requests: int
    read_count: int
    write_count: int
    unique_keys: int
    single_use_pct: float
    avg_inter_arrival_ms: float
    median_inter_arrival_ms: float
    p95_inter_arrival_ms: float


@dataclass
class PolicyResult:
    """Result of evaluating one (category, policy, D) combination."""
    category: str
    policy: str
    D_ms: int
    estimated_disk_reads: float
    estimated_flash_writes_bytes: float
    estimated_cache_blocks: float
    cost: float


@dataclass
class PolicyPlan:
    """Optimizer output: chosen policy per category and global settings."""
    capacity_blocks: int
    D_grid_ms: list[int]
    buffer_window_ms: int
    disk_read_cost_weight: float
    flash_write_cost_weight: float
    flash_storage_cost_weight: float
    category_policy: dict[str, str]  # category -> policy name
    category_D_ms: dict[str, int]  # category -> chosen D
    global_metrics: dict[str, Any] = field(default_factory=dict)
    per_category_results: dict[str, dict[str, Any]] = field(default_factory=dict)
