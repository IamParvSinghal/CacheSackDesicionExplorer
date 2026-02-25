"""Configuration and defaults for analysis and optimization.

Units (critical): All time is in MILLISECONDS (ms).
- Trace ts: milliseconds (see schema.TraceRecord).
- D_grid_ms: retention times in ms.
- buffer_window_ms: buffer cache window in ms.
Do not mix with seconds; unit mismatch makes TTL models invalid.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List

DEFAULT_D_GRID_MS = [
    1_000,
    5_000,
    30_000,
    120_000,
    600_000,
    3_600_000,
]

DEFAULT_CAPACITY_BLOCKS = 10_000
DEFAULT_BUFFER_WINDOW_MS = 2_000
DEFAULT_DISK_READ_COST_WEIGHT = 1.0
DEFAULT_FLASH_WRITE_COST_WEIGHT = 0.2
DEFAULT_FLASH_STORAGE_COST_WEIGHT = 0.0


@dataclass
class AnalysisConfig:
    """Configuration for analyze/optimize/explain/whatif."""
    trace_path: str = ""
    capacity_blocks: int = DEFAULT_CAPACITY_BLOCKS
    D_grid_ms: List[int] = field(default_factory=lambda: list(DEFAULT_D_GRID_MS))
    buffer_window_ms: int = DEFAULT_BUFFER_WINDOW_MS
    disk_read_cost_weight: float = DEFAULT_DISK_READ_COST_WEIGHT
    flash_write_cost_weight: float = DEFAULT_FLASH_WRITE_COST_WEIGHT
    flash_storage_cost_weight: float = DEFAULT_FLASH_STORAGE_COST_WEIGHT
    categories_yaml_path: str | None = None
    output_dir: str = "out"
    bucket_count: int | None = None  # If set, map category -> bucket_<hash % bucket_count>; production-style scaling
