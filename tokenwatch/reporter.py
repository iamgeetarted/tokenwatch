"""Static report rendering — table, JSON, CSV, markdown output formats."""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .models import CallRecord, UsageStats


def _fmt_tokens(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.2f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}k"
    return str(n)


def _fmt_cost(usd: float) -> str:
    return f"${usd:.6f}"


def print_summary_table(stats: "UsageStats") -> None:
    """Print a static Rich summary table to stdout."""
    try:
        from rich.console import Console
        from rich.table import Table, box as rbox
        from rich.text import Text
        from rich.rule import Rule
    except ImportError:
        _print_plain_summary(stats)
        return

    console = Console()
    console.print()
    console.print(Rule("[bold]tokenwatch — Usage Summary[/bold]", style="dim cyan"))
    console.print()

    # Top-level summary
    t = Table(box=rbox.SIMPLE, show_header=False, pad_edge=False, padding=(0, 2))
    t.add_column("Metric", style="bold cyan")
    t.add_column("Value", style="white", justify="right")
    t.add_row("Total calls", str(stats.total_calls))
    t.add_row("Total tokens", _fmt_tokens(stats.total_tokens))
    t.add_row("  ↳ input", _fmt_tokens(stats.total_input_tokens))
    t.add_row("  ↳ output", _fmt_tokens(stats.total_output_tokens))
    t.add_row("  ↳ cache reads", _fmt_tokens(stats.total_cache_read_tokens))
    t.add_row("Cache hit rate", f"{stats.cache_hit_rate * 100:.1f}%")
    t.add_row("Total cost", Text(_fmt_cost(stats.total_cost_usd), style="bold yellow"))
    t.add_row("Avg cost/call", _fmt_cost(stats.avg_cost_per_call))
    console.print(t)
    console.print()

    # Per-model table
    if stats.by_model:
        mt = Table(
            box=rbox.ROUNDED,
            show_header=True,
            header_style="bold cyan",
            border_style="dim",
            title="[bold]By Model[/bold]",
        )
        mt.add_column("Model", style="cyan")
        mt.add_column("Calls", justify="right", style="dim")
        mt.add_column("Input", justify="right")
        mt.add_column("Output", justify="right")
        mt.add_column("Cache↗", justify="right", style="dim green")
        mt.add_column("Cost (USD)", justify="right", style="bold yellow")
        mt.add_column("% total", justify="right", style="dim")

        for ms in sorted(stats.by_model.values(), key=lambda m: -m.cost_usd):
            pct = (ms.cost_usd / stats.total_cost_usd * 100) if stats.total_cost_usd else 0
            mt.add_row(
                ms.model,
                str(ms.calls),
                _fmt_tokens(ms.input_tokens),
                _fmt_tokens(ms.output_tokens),
                _fmt_tokens(ms.cache_read_tokens),
                _fmt_cost(ms.cost_usd),
                f"{pct:.1f}%",
            )
        console.print(mt)
        console.print()


def _print_plain_summary(stats: "UsageStats") -> None:
    print(f"Calls: {stats.total_calls}")
    print(f"Tokens: {stats.total_tokens:,} (in: {stats.total_input_tokens:,}, out: {stats.total_output_tokens:,})")
    print(f"Cost: {_fmt_cost(stats.total_cost_usd)}")
    for ms in sorted(stats.by_model.values(), key=lambda m: -m.cost_usd):
        print(f"  {ms.model}: {ms.calls} calls  {_fmt_cost(ms.cost_usd)}")


def to_json(records: "list[CallRecord]") -> str:
    return json.dumps([r.to_dict() for r in records], indent=2)


def to_csv(records: "list[CallRecord]") -> str:
    if not records:
        return "model,input_tokens,output_tokens,cache_write_tokens,cache_read_tokens,cost_usd,label,project,timestamp\n"
    buf = io.StringIO()
    writer = csv.DictWriter(
        buf,
        fieldnames=["model", "input_tokens", "output_tokens", "cache_write_tokens",
                    "cache_read_tokens", "cost_usd", "label", "project", "timestamp"],
    )
    writer.writeheader()
    for r in records:
        d = r.to_dict()
        d["cost_usd"] = f"{r.cost:.8f}"
        writer.writerow(d)
    return buf.getvalue()


def to_markdown(stats: "UsageStats", records: "list[CallRecord]") -> str:
    lines = [
        "# tokenwatch Usage Report\n",
        "## Summary\n",
        "| Metric | Value |",
        "|--------|-------|",
        f"| Total calls | {stats.total_calls} |",
        f"| Total tokens | {stats.total_tokens:,} |",
        f"| Input tokens | {stats.total_input_tokens:,} |",
        f"| Output tokens | {stats.total_output_tokens:,} |",
        f"| Cache reads | {stats.total_cache_read_tokens:,} |",
        f"| Cache hit rate | {stats.cache_hit_rate * 100:.1f}% |",
        f"| Total cost | {_fmt_cost(stats.total_cost_usd)} |",
        f"| Avg cost/call | {_fmt_cost(stats.avg_cost_per_call)} |",
        "",
        "## By Model\n",
        "| Model | Calls | Input | Output | Cache↗ | Cost |",
        "|-------|-------|-------|--------|--------|------|",
    ]
    for ms in sorted(stats.by_model.values(), key=lambda m: -m.cost_usd):
        lines.append(
            f"| {ms.model} | {ms.calls} | {ms.input_tokens:,} "
            f"| {ms.output_tokens:,} | {ms.cache_read_tokens:,} | {_fmt_cost(ms.cost_usd)} |"
        )
    lines += ["", "## Recent Calls\n",
              "| Timestamp | Model | In | Out | Cost | Label |",
              "|-----------|-------|-----|-----|------|-------|"]
    for r in records[:20]:
        ts = r.timestamp[:19].replace("T", " ")
        lines.append(
            f"| {ts} | {r.model} | {r.input_tokens:,} "
            f"| {r.output_tokens:,} | {_fmt_cost(r.cost)} | {r.label} |"
        )
    return "\n".join(lines) + "\n"
