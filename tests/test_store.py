"""Tests for tokenwatch.store — JSONL persistence."""

import json
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from tokenwatch.models import CallRecord
from tokenwatch.store import record, load_records, clear_store, iter_records


@pytest.fixture()
def tmp_store(tmp_path: Path) -> Path:
    return tmp_path / "calls.jsonl"


def _make_record(**kwargs) -> CallRecord:
    defaults = {"model": "gpt-4o", "input_tokens": 100, "output_tokens": 50}
    defaults.update(kwargs)
    return CallRecord(**defaults)  # type: ignore[arg-type]


class TestRecord:
    def test_creates_file(self, tmp_store: Path):
        record(_make_record(), store_path=tmp_store)
        assert tmp_store.exists()

    def test_appends_jsonl(self, tmp_store: Path):
        record(_make_record(label="first"), store_path=tmp_store)
        record(_make_record(label="second"), store_path=tmp_store)
        lines = [l for l in tmp_store.read_text().splitlines() if l.strip()]
        assert len(lines) == 2
        obj = json.loads(lines[0])
        assert obj["label"] in ("first", "second")

    def test_record_is_valid_json(self, tmp_store: Path):
        cr = _make_record(label="test", project="myproj")
        record(cr, store_path=tmp_store)
        line = tmp_store.read_text().strip()
        obj = json.loads(line)
        assert obj["model"] == "gpt-4o"
        assert obj["label"] == "test"
        assert obj["project"] == "myproj"


class TestLoadRecords:
    def test_empty_store(self, tmp_store: Path):
        records = load_records(tmp_store)
        assert records == []

    def test_missing_file(self, tmp_path: Path):
        records = load_records(tmp_path / "nonexistent.jsonl")
        assert records == []

    def test_load_all(self, tmp_store: Path):
        for i in range(5):
            record(_make_record(input_tokens=i * 100), store_path=tmp_store)
        records = load_records(tmp_store)
        assert len(records) == 5

    def test_filter_by_model(self, tmp_store: Path):
        record(_make_record(model="gpt-4o"), store_path=tmp_store)
        record(_make_record(model="claude-sonnet-4-6"), store_path=tmp_store)
        records = load_records(tmp_store, model="gpt-4o")
        assert all(r.model == "gpt-4o" for r in records)
        assert len(records) == 1

    def test_filter_by_project(self, tmp_store: Path):
        record(_make_record(project="alpha"), store_path=tmp_store)
        record(_make_record(project="beta"), store_path=tmp_store)
        records = load_records(tmp_store, project="alpha")
        assert len(records) == 1
        assert records[0].project == "alpha"

    def test_filter_since(self, tmp_store: Path):
        old = _make_record()
        old.timestamp = (datetime.now(timezone.utc) - timedelta(days=10)).isoformat()
        record(old, store_path=tmp_store)

        recent = _make_record()
        record(recent, store_path=tmp_store)

        since = datetime.now(timezone.utc) - timedelta(days=1)
        records = load_records(tmp_store, since=since)
        assert len(records) == 1


class TestClearStore:
    def test_clear_returns_count(self, tmp_store: Path):
        for _ in range(3):
            record(_make_record(), store_path=tmp_store)
        n = clear_store(tmp_store)
        assert n == 3
        assert not tmp_store.exists()

    def test_clear_nonexistent(self, tmp_store: Path):
        n = clear_store(tmp_store)
        assert n == 0
