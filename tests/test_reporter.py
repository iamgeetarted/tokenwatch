"""Tests for tokenwatch.reporter — export formats."""

from tokenwatch.models import CallRecord, UsageStats
from tokenwatch.reporter import to_json, to_csv, to_markdown
import json
import csv
import io


def _make_stats() -> tuple[UsageStats, list[CallRecord]]:
    records = [
        CallRecord("claude-haiku-4-5-20251001", 1000, 200, label="search"),
        CallRecord("claude-sonnet-4-6", 3000, 600, label="summarize"),
        CallRecord("gpt-4o", 500, 100, cache_read_tokens=250, label="review"),
    ]
    return UsageStats.from_records(records), records


class TestToJson:
    def test_returns_valid_json(self):
        _, records = _make_stats()
        text = to_json(records)
        data = json.loads(text)
        assert isinstance(data, list)
        assert len(data) == 3

    def test_fields_present(self):
        _, records = _make_stats()
        data = json.loads(to_json(records))
        for row in data:
            assert "model" in row
            assert "input_tokens" in row
            assert "output_tokens" in row
            assert "timestamp" in row

    def test_empty_records(self):
        text = to_json([])
        assert json.loads(text) == []


class TestToCsv:
    def test_valid_csv(self):
        _, records = _make_stats()
        text = to_csv(records)
        reader = csv.DictReader(io.StringIO(text))
        rows = list(reader)
        assert len(rows) == 3

    def test_header_row(self):
        text = to_csv([])
        first_line = text.splitlines()[0]
        assert "model" in first_line
        assert "input_tokens" in first_line
        assert "cost_usd" in first_line

    def test_model_values(self):
        _, records = _make_stats()
        text = to_csv(records)
        reader = csv.DictReader(io.StringIO(text))
        models = {row["model"] for row in reader}
        assert "claude-haiku-4-5-20251001" in models


class TestToMarkdown:
    def test_contains_headings(self):
        stats, records = _make_stats()
        text = to_markdown(stats, records)
        assert "# tokenwatch" in text
        assert "## Summary" in text
        assert "## By Model" in text

    def test_contains_model_names(self):
        stats, records = _make_stats()
        text = to_markdown(stats, records)
        assert "claude-haiku-4-5-20251001" in text
        assert "claude-sonnet-4-6" in text

    def test_total_calls_in_summary(self):
        stats, records = _make_stats()
        text = to_markdown(stats, records)
        assert "3" in text  # 3 total calls

    def test_empty_records_graceful(self):
        stats = UsageStats.from_records([])
        text = to_markdown(stats, [])
        assert "# tokenwatch" in text
