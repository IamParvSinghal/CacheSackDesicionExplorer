"""Ghost cache: per-key last (and second-last) access timestamps for TTL modeling."""

from __future__ import annotations

from collections import defaultdict
from typing import Iterator

from .schema import TraceRecord


class GhostCache:
    """
    Stores last and second-last access time per key.
    Used to compute inter-arrival times and classify hit/miss under TTL.
    """

    def __init__(self) -> None:
        # key -> [most recent ts, second most recent ts] (newest first)
        self._access: dict[str | int, list[int]] = defaultdict(list)

    def update(self, key: str | int, ts: int) -> None:
        times = self._access[key]
        if not times:
            times.append(ts)
            return
        if ts > times[0]:
            times.insert(0, ts)
        elif len(times) == 1 or ts > times[1]:
            if len(times) >= 2:
                times[1] = ts
            else:
                times.append(ts)
        if len(times) > 2:
            times.pop()
        return

    def feed_trace(self, records: list[TraceRecord]) -> None:
        for r in records:
            self.update(r.key, r.ts)

    def last_access(self, key: str | int) -> int | None:
        times = self._access.get(key)
        return times[0] if times else None

    def second_last_access(self, key: str | int) -> int | None:
        times = self._access.get(key)
        return times[1] if times and len(times) >= 2 else None

    def inter_arrival_ms(self, key: str | int) -> int | None:
        """Time between second-last and last access. None if fewer than 2 accesses."""
        t1 = self.second_last_access(key)
        t2 = self.last_access(key)
        if t1 is None or t2 is None:
            return None
        return t2 - t1

    def access_count(self, key: str | int) -> int:
        """Number of recorded accesses (1 or 2 in our implementation)."""
        times = self._access.get(key)
        return len(times) if times else 0

    def keys(self) -> Iterator[str | int]:
        yield from self._access.keys()

    def __len__(self) -> int:
        return len(self._access)
