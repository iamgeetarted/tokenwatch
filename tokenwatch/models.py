"""Pricing table and data models for tokenwatch."""

from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Any

# ---------------------------------------------------------------------------
# Pricing table (USD per million tokens, as of 2026-05)
# ---------------------------------------------------------------------------

_PRICING: dict[str, dict[str, float]] = {
    # Claude 4 family
    "claude-opus-4-7":           {"input": 15.0,  "output": 75.0,  "cache_write": 18.75, "cache_read": 1.5},
    "claude-opus-4-6":           {"input": 15.0,  "output": 75.0,  "cache_write": 18.75, "cache_read": 1.5},
    "claude-sonnet-4-6":         {"input": 3.0,   "output": 15.0,  "cache_write": 3.75,  "cache_read": 0.3},
    "claude-haiku-4-5-20251001": {"input": 0.8,   "output": 4.0,   "cache_write": 1.0,   "cache_read": 0.08},
    # Claude 3.5 family (legacy)
    "claude-3-5-sonnet-20241022": {"input": 3.0,  "output": 15.0,  "cache_write": 3.75,  "cache_read": 0.3},
    "claude-3-5-haiku-20241022":  {"input": 0.8,  "output": 4.0,   "cache_write": 1.0,   "cache_read": 0.08},
    "claude-3-opus-20240229":     {"input": 15.0, "output": 75.0,  "cache_write": 18.75, "cache_read": 1.5},
    # OpenAI (for comparison)
    "gpt-4o":                     {"input": 2.5,  "output": 10.0,  "cache_write": 0.0,   "cache_read": 1.25},
    "gpt-4o-mini":                {"input": 0.15, "output": 0.6,   "cache_write": 0.0,   "cache_read": 0.075},
    "gpt-4-turbo":                {"input": 10.0, "output": 30.0,  "cache_write": 0.0,   "cache_read": 0.0},
    "o1":                         {"input": 15.0, "output": 60.0,  "cache_write": 0.0,   "cache_read": 7.5},
}


def get_pricing(model: str) -> dict[str, float] | None:
    """Return pricing dict for *model*, or None if unknown."""
    return _PRICING.get(model)


def known_models() -> list[str]:
    return sorted(_PRICING.keys())


def cost_usd(
    model: str,
    input_tokens: int,
    output_tokens: int,
    cache_write_tokens: int = 0,
    cache_read_tokens: int = 0,
) -> float:
    """Compute cost in USD for a given token usage."""
    p = _PRICING.get(model)
    if p is None:
        return 0.0
    return (
        input_tokens * p["input"]
        + output_tokens * p["output"]
        + cache_write_tokens * p["cache_write"]
        + cache_read_tokens * p["cache_read"]
    ) / 1_000_000


# ---------------------------------------------------------------------------
# Call record
# ---------------------------------------------------------------------------

@dataclass
class CallRecord:
    """A single LLM API call captured by tokenwatch."""

    model: str
    input_tokens: int
    output_tokens: int
    cache_write_tokens: int = 0
    cache_read_tokens: int = 0
    label: str = ""
    project: str = ""
    timestamp: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens

    @property
    def cost(self) -> float:
        return cost_usd(
            self.model,
            self.input_tokens,
            self.output_tokens,
            self.cache_write_tokens,
            self.cache_read_tokens,
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "CallRecord":
        return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})


# ---------------------------------------------------------------------------
# Aggregate stats
# ---------------------------------------------------------------------------

@dataclass
class UsageStats:
    """Aggregated statistics across a set of CallRecords."""

    total_calls: int = 0
    total_input_tokens: int = 0
    total_output_tokens: int = 0
    total_cache_write_tokens: int = 0
    total_cache_read_tokens: int = 0
    total_cost_usd: float = 0.0
    by_model: dict[str, "ModelStats"] = field(default_factory=dict)

    @classmethod
    def from_records(cls, records: list[CallRecord]) -> "UsageStats":
        stats = cls()
        stats.total_calls = len(records)
        for r in records:
            stats.total_input_tokens += r.input_tokens
            stats.total_output_tokens += r.output_tokens
            stats.total_cache_write_tokens += r.cache_write_tokens
            stats.total_cache_read_tokens += r.cache_read_tokens
            stats.total_cost_usd += r.cost
            if r.model not in stats.by_model:
                stats.by_model[r.model] = ModelStats(model=r.model)
            stats.by_model[r.model].add(r)
        return stats

    @property
    def total_tokens(self) -> int:
        return self.total_input_tokens + self.total_output_tokens

    @property
    def avg_cost_per_call(self) -> float:
        return self.total_cost_usd / self.total_calls if self.total_calls else 0.0

    @property
    def cache_hit_rate(self) -> float:
        """Fraction of input tokens that came from cache reads."""
        total_in = self.total_input_tokens + self.total_cache_read_tokens
        if total_in == 0:
            return 0.0
        return self.total_cache_read_tokens / total_in


@dataclass
class ModelStats:
    model: str
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cache_write_tokens: int = 0
    cache_read_tokens: int = 0
    cost_usd: float = 0.0

    def add(self, r: CallRecord) -> None:
        self.calls += 1
        self.input_tokens += r.input_tokens
        self.output_tokens += r.output_tokens
        self.cache_write_tokens += r.cache_write_tokens
        self.cache_read_tokens += r.cache_read_tokens
        self.cost_usd += r.cost
