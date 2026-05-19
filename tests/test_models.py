"""Tests for tokenwatch.models — pricing, CallRecord, UsageStats."""

import pytest
from tokenwatch.models import (
    cost_usd,
    CallRecord,
    UsageStats,
    ModelStats,
    get_pricing,
    known_models,
)


class TestCostCalc:
    def test_known_model_basic(self):
        # claude-haiku-4-5: $0.8 input / $4.0 output per 1M
        cost = cost_usd("claude-haiku-4-5-20251001", input_tokens=1_000_000, output_tokens=0)
        assert abs(cost - 0.8) < 1e-9

    def test_known_model_output(self):
        cost = cost_usd("claude-haiku-4-5-20251001", input_tokens=0, output_tokens=1_000_000)
        assert abs(cost - 4.0) < 1e-9

    def test_cache_read_cheaper_than_input(self):
        p = get_pricing("claude-sonnet-4-6")
        assert p is not None
        assert p["cache_read"] < p["input"]

    def test_unknown_model_returns_zero(self):
        cost = cost_usd("some-unknown-model-xyz", input_tokens=100_000, output_tokens=50_000)
        assert cost == 0.0

    def test_zero_tokens_is_zero_cost(self):
        cost = cost_usd("claude-opus-4-7", input_tokens=0, output_tokens=0)
        assert cost == 0.0

    def test_known_models_not_empty(self):
        models = known_models()
        assert len(models) >= 5
        assert "claude-sonnet-4-6" in models


class TestCallRecord:
    def test_total_tokens(self):
        cr = CallRecord(model="gpt-4o", input_tokens=1000, output_tokens=500)
        assert cr.total_tokens == 1500

    def test_cost_computed(self):
        # gpt-4o: $2.5 input / $10.0 output per 1M
        cr = CallRecord(model="gpt-4o", input_tokens=1_000_000, output_tokens=1_000_000)
        assert abs(cr.cost - 12.5) < 1e-6

    def test_roundtrip_dict(self):
        cr = CallRecord(
            model="claude-haiku-4-5-20251001",
            input_tokens=200,
            output_tokens=80,
            label="test",
            project="proj",
        )
        d = cr.to_dict()
        cr2 = CallRecord.from_dict(d)
        assert cr2.model == cr.model
        assert cr2.input_tokens == cr.input_tokens
        assert cr2.output_tokens == cr.output_tokens
        assert cr2.label == cr.label

    def test_cache_tokens_default_zero(self):
        cr = CallRecord(model="gpt-4o", input_tokens=100, output_tokens=50)
        assert cr.cache_write_tokens == 0
        assert cr.cache_read_tokens == 0


class TestUsageStats:
    def _make_records(self) -> list[CallRecord]:
        return [
            CallRecord("claude-haiku-4-5-20251001", 1000, 200, label="a"),
            CallRecord("claude-haiku-4-5-20251001", 500, 100, label="b"),
            CallRecord("claude-sonnet-4-6", 2000, 400, label="c"),
        ]

    def test_total_calls(self):
        stats = UsageStats.from_records(self._make_records())
        assert stats.total_calls == 3

    def test_total_tokens(self):
        records = self._make_records()
        stats = UsageStats.from_records(records)
        expected_input = sum(r.input_tokens for r in records)
        expected_output = sum(r.output_tokens for r in records)
        assert stats.total_input_tokens == expected_input
        assert stats.total_output_tokens == expected_output
        assert stats.total_tokens == expected_input + expected_output

    def test_by_model_keys(self):
        stats = UsageStats.from_records(self._make_records())
        assert "claude-haiku-4-5-20251001" in stats.by_model
        assert "claude-sonnet-4-6" in stats.by_model

    def test_total_cost_sum(self):
        records = self._make_records()
        stats = UsageStats.from_records(records)
        expected = sum(r.cost for r in records)
        assert abs(stats.total_cost_usd - expected) < 1e-12

    def test_empty_records(self):
        stats = UsageStats.from_records([])
        assert stats.total_calls == 0
        assert stats.total_cost_usd == 0.0
        assert stats.avg_cost_per_call == 0.0

    def test_cache_hit_rate_zero_when_no_cache(self):
        records = [CallRecord("gpt-4o", 1000, 200)]
        stats = UsageStats.from_records(records)
        assert stats.cache_hit_rate == 0.0

    def test_cache_hit_rate_with_cache(self):
        records = [CallRecord("claude-sonnet-4-6", 800, 200, cache_read_tokens=200)]
        stats = UsageStats.from_records(records)
        # 200 cache reads / (800 input + 200 cache reads) = 0.2
        assert abs(stats.cache_hit_rate - 0.2) < 1e-9
