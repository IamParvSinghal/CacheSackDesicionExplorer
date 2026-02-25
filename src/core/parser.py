"""Trace parser: read JSONL and produce list of TraceRecord with categories."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Iterator

from .categories import load_category_rules, derive_category
from .schema import TraceRecord


def parse_trace(
    path: str | Path,
    category_rules_path: str | Path | None = None,
) -> list[TraceRecord]:
    """
    Parse a JSONL trace file. Each line: ts (milliseconds), key, op, category?, size?.
    If category missing, derive from rules or use 'default'.
    ts must be in milliseconds for correct TTL behavior.
    """
    path = Path(path)
    rules = load_category_rules(category_rules_path) if category_rules_path else {}
    records: list[TraceRecord] = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                d = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(d, dict):
                continue
            ts = d.get("ts")
            key = d.get("key")
            if ts is None or key is None:
                continue
            op = str(d.get("op", "READ")).upper()
            if op not in ("READ", "WRITE"):
                op = "READ"
            explicit_cat = d.get("category")
            category = derive_category(key, explicit_cat, rules)
            size = int(d.get("size", 1))
            if size < 1:
                size = 1
            rec = TraceRecord(ts=ts, key=key, op=op, category=category, size=size)
            records.append(rec)
    return records


def iter_trace(path: str | Path) -> Iterator[TraceRecord]:
    """Stream trace records (no category derivation; category must be in trace)."""
    path = Path(path)
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                d = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(d, dict) or "ts" not in d or "key" not in d:
                continue
            yield TraceRecord.from_dict(d)
