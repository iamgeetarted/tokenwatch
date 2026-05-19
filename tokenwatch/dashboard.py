"""Live Rich dashboard — real-time token usage and cost display."""

from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .models import UsageStats


def _fmt_tokens(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.2f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}k"
    return str(n)


def _fmt_cost(usd: float) -> str:
    if usd >= 1.0:
        return f"${usd:.4f}"
    return f"${usd:.6f}"


def _build_layout(stats: "UsageStats", since_label: str, refresh_count: int) -> "object":
    """Build the Rich renderable for one dashboard frame."""
    from rich.console import Console
    from rich.layout import Layout
    from rich.panel import Panel
    from rich.table import Table, box as rbox
    from rich.text import Text
    from rich.rule import Rule

    # ── Top summary row ─────────────────────────────────────────────────────
    summary = Table(box=rbox.SIMPLE, show_header=False, pad_edge=False, padding=(0, 3))
    summary.add_column("Metric", style="bold cyan", no_wrap=True)
    summary.add_column("Value", style="white", justify="right")

    summary.add_row("API calls", str(stats.total_calls))
    summary.add_row("Total tokens", _fmt_tokens(stats.total_tokens))
    summary.add_row("Input tokens", _fmt_tokens(stats.total_input_tokens))
    summary.add_row("Output tokens", _fmt_tokens(stats.total_output_tokens))
    summary.add_row("Cache reads", _fmt_tokens(stats.total_cache_read_tokens))
    summary.add_row("Cache hit rate", f"{stats.cache_hit_rate * 100:.1f}%")
    summary.add_row(
        "Total cost",
        Text(_fmt_cost(stats.total_cost_usd), style="bold yellow"),
    )
    summary.add_row("Avg cost/call", _fmt_cost(stats.avg_cost_per_call))

    summary_panel = Panel(
        summary,
        title=f"[bold]tokenwatch[/bold] — [dim]{since_label}[/dim]",
        border_style="cyan",
        padding=(0, 1),
    )

    # ── Per-model breakdown ──────────────────────────────────────────────────
    model_table = Table(
        box=rbox.ROUNDED,
        show_header=True,
        header_style="bold cyan",
        border_style="dim",
        title="[bold]By Model[/bold]",
        pad_edge=True,
    )
    model_table.add_column("Model", style="cyan", no_wrap=True)
    model_table.add_column("Calls", justify="right", style="dim")
    model_table.add_column("Input", justify="right")
    model_table.add_column("Output", justify="right")
    model_table.add_column("Cache↗", justify="right", style="dim green")
    model_table.add_column("Cost (USD)", justify="right", style="bold yellow")
    model_table.add_column("% of total", justify="right", style="dim")

    if stats.by_model:
        for ms in sorted(stats.by_model.values(), key=lambda m: -m.cost_usd):
            pct = (ms.cost_usd / stats.total_cost_usd * 100) if stats.total_cost_usd else 0
            model_table.add_row(
                ms.model,
                str(ms.calls),
                _fmt_tokens(ms.input_tokens),
                _fmt_tokens(ms.output_tokens),
                _fmt_tokens(ms.cache_read_tokens),
                _fmt_cost(ms.cost_usd),
                f"{pct:.1f}%",
            )
    else:
        model_table.add_row("[dim]no data[/dim]", "", "", "", "", "", "")

    # Footer: refresh indicator
    ts = datetime.now(timezone.utc).strftime("%H:%M:%S UTC")
    footer = f"[dim]Last refresh: {ts}  (refresh #{refresh_count})  Press Ctrl-C to quit[/dim]"

    from rich.columns import Columns
    from rich import box

    layout = Table.grid(expand=True, padding=0)
    layout.add_row(summary_panel)
    layout.add_row(model_table)
    layout.add_row(Text(footer, justify="center"))
    return layout


def show_live_dashboard(
    store_path: Path,
    since_label: str = "all time",
    since: "datetime | None" = None,
    model_filter: str | None = None,
    project_filter: str | None = None,
    interval: float = 3.0,
) -> None:
    """Display a live-updating Rich dashboard of token usage.

    Re-reads the store every *interval* seconds so new calls recorded by other
    processes appear automatically — no restart required.

    Args:
        store_path:     Path to the JSONL call log.
        since_label:    Human-readable time window shown in the panel title.
        since:          Optional datetime cutoff for filtering records.
        model_filter:   Show only calls for this model.
        project_filter: Show only calls for this project.
        interval:       Seconds between dashboard refreshes.
    """
    from rich.console import Console
    from rich.live import Live
    from .store import load_records
    from .models import UsageStats

    console = Console()
    refresh_count = 0

    try:
        with Live(
            console=console,
            refresh_per_second=1,
            screen=False,
        ) as live:
            while True:
                records = load_records(
                    store_path=store_path,
                    since=since,
                    model=model_filter,
                    project=project_filter,
                )
                stats = UsageStats.from_records(records)
                refresh_count += 1
                live.update(_build_layout(stats, since_label, refresh_count))
                time.sleep(interval)
    except KeyboardInterrupt:
        console.print("\n[dim]Dashboard stopped.[/dim]")
