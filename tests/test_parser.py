"""Tests for trace parsing and schema validation."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pytest

from src.core.schema import TraceRecord, POLICY_NAMES
from src.core.parser import parse_trace


def test_trace_record_from_dict() -> None:
    d = {"ts": 100, "key": "k1", "op": "READ", "category": "hot", "size": 2}
    r = TraceRecord.from_dict(d)
    assert r.ts == 100
    assert r.key == "k1"
    assert r.op == "READ"
    assert r.category == "hot"
    assert r.size == 2


def test_trace_record_defaults() -> None:
    d = {"ts": 0, "key": 1}
    r = TraceRecord.from_dict(d)
    assert r.op == "READ"
    assert r.category == "default"
    assert r.size == 1


def test_parser_valid_jsonl() -> None:
    with tempfile.NamedTemporaryFile(mode="w", suffix=".jsonl", delete=False) as f:
        f.write('{"ts": 0, "key": "a", "op": "READ", "category": "c1"}\n')
        f.write('{"ts": 100, "key": "b", "op": "WRITE", "category": "c2", "size": 4}\n')
        path = f.name
    try:
        records = parse_trace(path)
        assert len(records) == 2
        assert records[0].ts == 0 and records[0].key == "a" and records[0].category == "c1"
        assert records[1].ts == 100 and records[1].op == "WRITE" and records[1].size == 4
    finally:
        Path(path).unlink(missing_ok=True)


def test_parser_skips_invalid_lines() -> None:
    with tempfile.NamedTemporaryFile(mode="w", suffix=".jsonl", delete=False) as f:
        f.write('{"ts": 0, "key": "a"}\n')
        f.write('not json\n')
        f.write('{"ts": 100, "key": "b"}\n')
        path = f.name
    try:
        records = parse_trace(path)
        assert len(records) == 2
    finally:
        Path(path).unlink(missing_ok=True)


def test_policy_names_exact() -> None:
    assert "NeverAdmit" in POLICY_NAMES
    assert "AdmitOnSecondMiss" in POLICY_NAMES
    assert "AdmitOnMiss" in POLICY_NAMES
    assert "AdmitOnWrite" in POLICY_NAMES
    assert len(POLICY_NAMES) == 4
