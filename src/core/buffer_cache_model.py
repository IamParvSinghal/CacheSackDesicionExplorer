"""Simple TTL-window buffer cache model: d <= B => buffer hit (no disk read)."""

from __future__ import annotations

# Buffer cache is implemented inside ttl_model: when we have a flash miss,
# we treat buffer hit when inter-arrival d <= buffer_window_ms.
# So this module just documents the model and can expose a helper if needed.


def buffer_hit(d_ms: int, buffer_window_ms: int) -> bool:
    """True if inter-arrival d_ms is within buffer window (buffer hit, no disk read)."""
    return d_ms <= buffer_window_ms
