"""AI-powered cost optimization advisor — streams suggestions from Claude."""

from __future__ import annotations

import os
import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .models import UsageStats, CallRecord


def stream_advice(
    stats: "UsageStats",
    records: "list[CallRecord]",
    model: str = "claude-haiku-4-5-20251001",
) -> None:
    """Stream cost-optimization advice from Claude based on actual usage patterns.

    Analyzes token distribution, cache hit rates, model selection, and
    input/output ratios to generate actionable recommendations.

    Args:
        stats:   Aggregated usage statistics.
        records: Individual call records for pattern analysis.
        model:   Claude model to use for advice generation.
    """
    try:
        import anthropic
    except ImportError:
        print("pip install anthropic  # required for tokenwatch advice", file=sys.stderr)
        return

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print(
            "ANTHROPIC_API_KEY is not set — export it to use tokenwatch advice",
            file=sys.stderr,
        )
        return

    if not records:
        print("No call records to analyze.")
        return

    # Summarize patterns for the prompt
    model_lines = []
    for ms in sorted(stats.by_model.values(), key=lambda m: -m.cost_usd):
        ratio = ms.output_tokens / ms.input_tokens if ms.input_tokens else 0
        cache_rate = (
            ms.cache_read_tokens / (ms.input_tokens + ms.cache_read_tokens)
            if (ms.input_tokens + ms.cache_read_tokens) > 0
            else 0
        )
        model_lines.append(
            f"- {ms.model}: {ms.calls} calls, "
            f"{ms.input_tokens:,} input / {ms.output_tokens:,} output tokens, "
            f"cache hit rate {cache_rate:.1%}, "
            f"output/input ratio {ratio:.2f}, "
            f"cost ${ms.cost_usd:.6f}"
        )

    # Sample high-cost calls for context
    high_cost = sorted(records, key=lambda r: r.cost, reverse=True)[:5]
    high_cost_lines = []
    for r in high_cost:
        high_cost_lines.append(
            f"  [{r.model}] in={r.input_tokens} out={r.output_tokens} "
            f"cost=${r.cost:.6f} label='{r.label}'"
        )

    prompt = f"""You are an expert in LLM API cost optimization. Analyze the following usage data and give 3-5 specific, actionable recommendations to reduce cost while maintaining quality.

## Usage Summary
- Total calls: {stats.total_calls}
- Total tokens: {stats.total_tokens:,} (input: {stats.total_input_tokens:,}, output: {stats.total_output_tokens:,})
- Total cost: ${stats.total_cost_usd:.6f}
- Average cost per call: ${stats.avg_cost_per_call:.6f}
- Cache hit rate: {stats.cache_hit_rate:.1%}

## By Model
{chr(10).join(model_lines)}

## Top 5 Most Expensive Calls
{chr(10).join(high_cost_lines) if high_cost_lines else "  (none)"}

## Instructions
- Be specific: mention exact models, token counts, and estimated savings
- If cache hit rate is low, explain prompt caching strategy
- If output/input ratio is high, suggest ways to constrain output length
- If using expensive models for simple tasks, suggest cheaper alternatives
- Format as numbered Markdown list with **bold** key points
- End with a one-line estimated monthly savings if the top suggestion is implemented
"""

    client = anthropic.Anthropic(api_key=api_key)

    try:
        from rich.console import Console
        from rich.rule import Rule
        console = Console()
        console.print()
        console.print(Rule("[bold cyan]Cost Optimization Advice[/bold cyan]"))
        console.print()
    except ImportError:
        print("\n--- Cost Optimization Advice ---\n")

    with client.messages.stream(
        model=model,
        max_tokens=1024,
        messages=[{"role": "user", "content": prompt}],
    ) as stream:
        for text in stream.text_stream:
            print(text, end="", flush=True)
    print()
