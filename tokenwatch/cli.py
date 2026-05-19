"""Command-line interface for tokenwatch."""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import __version__
from .store import default_store_path


# ---------------------------------------------------------------------------
# Date parsing helpers
# ---------------------------------------------------------------------------

def _parse_since(value: str) -> datetime:
    v = value.strip().lower()
    now = datetime.now(timezone.utc)
    if v == "today":
        return now.replace(hour=0, minute=0, second=0, microsecond=0)
    if v == "yesterday":
        return (now - timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    if v in ("week", "this week"):
        return (now - timedelta(days=7)).replace(hour=0, minute=0, second=0, microsecond=0)
    if v in ("month", "this month"):
        return (now - timedelta(days=30)).replace(hour=0, minute=0, second=0, microsecond=0)
    if v.endswith(" days") or v.endswith(" day"):
        try:
            n = int(v.split()[0])
            return (now - timedelta(days=n)).replace(hour=0, minute=0, second=0, microsecond=0)
        except (ValueError, IndexError):
            pass
    try:
        dt = datetime.strptime(value, "%Y-%m-%d")
        return dt.replace(tzinfo=timezone.utc)
    except ValueError:
        pass
    raise argparse.ArgumentTypeError(
        f"Cannot parse --since '{value}'. Use: today, yesterday, week, month, YYYY-MM-DD, or 'N days'."
    )


# ---------------------------------------------------------------------------
# Sub-command implementations
# ---------------------------------------------------------------------------

def _cmd_log(args: argparse.Namespace) -> int:
    from .store import load_records
    from .models import UsageStats
    from .reporter import print_summary_table, to_json, to_csv, to_markdown

    since = _parse_since(args.since) if args.since else None
    store = Path(args.store) if args.store else default_store_path()
    records = load_records(store_path=store, since=since, model=args.model, project=args.project)

    if not records:
        try:
            from rich.console import Console
            Console().print("[dim]No records found.[/dim]")
        except ImportError:
            print("No records found.")
        return 0

    stats = UsageStats.from_records(records)

    if args.format == "json":
        text = to_json(records)
        if args.output:
            Path(args.output).write_text(text, encoding="utf-8")
            print(f"Exported to {args.output}")
        else:
            print(text)
    elif args.format == "csv":
        text = to_csv(records)
        if args.output:
            Path(args.output).write_text(text, encoding="utf-8")
            print(f"Exported to {args.output}")
        else:
            print(text)
    elif args.format == "markdown":
        text = to_markdown(stats, records)
        if args.output:
            Path(args.output).write_text(text, encoding="utf-8")
            print(f"Exported to {args.output}")
        else:
            print(text)
    else:
        print_summary_table(stats)

    return 0


def _cmd_watch(args: argparse.Namespace) -> int:
    from .dashboard import show_live_dashboard

    since = _parse_since(args.since) if args.since else None
    since_label = args.since or "all time"
    store = Path(args.store) if args.store else default_store_path()

    show_live_dashboard(
        store_path=store,
        since_label=since_label,
        since=since,
        model_filter=args.model,
        project_filter=args.project,
        interval=args.interval,
    )
    return 0


def _cmd_advice(args: argparse.Namespace) -> int:
    from .store import load_records
    from .models import UsageStats
    from .advisor import stream_advice

    since = _parse_since(args.since) if args.since else None
    store = Path(args.store) if args.store else default_store_path()
    records = load_records(store_path=store, since=since, model=args.model, project=args.project)

    if not records:
        try:
            from rich.console import Console
            Console().print("[dim]No records found — nothing to analyze.[/dim]")
        except ImportError:
            print("No records found — nothing to analyze.")
        return 0

    stats = UsageStats.from_records(records)
    stream_advice(stats, records, model=args.ai_model)
    return 0


def _cmd_log_call(args: argparse.Namespace) -> int:
    """Manually log a single API call to the store."""
    from .tracker import log_call

    store = Path(args.store) if args.store else default_store_path()
    cr = log_call(
        model=args.model,
        input_tokens=args.input_tokens,
        output_tokens=args.output_tokens,
        cache_write_tokens=args.cache_write or 0,
        cache_read_tokens=args.cache_read or 0,
        label=args.label or "",
        project=args.project or "",
        store_path=store,
    )
    try:
        from rich.console import Console
        Console().print(
            f"[bold green]✓[/bold green] Logged: [cyan]{cr.model}[/cyan]  "
            f"in={cr.input_tokens} out={cr.output_tokens}  "
            f"[yellow]cost=${cr.cost:.6f}[/yellow]"
        )
    except ImportError:
        print(f"Logged: {cr.model}  in={cr.input_tokens} out={cr.output_tokens}  cost=${cr.cost:.6f}")
    return 0


def _cmd_clear(args: argparse.Namespace) -> int:
    from .store import clear_store

    store = Path(args.store) if args.store else default_store_path()
    if not args.yes:
        ans = input("Delete ALL call records? This cannot be undone. [y/N] ").strip().lower()
        if ans not in ("y", "yes"):
            print("Aborted.")
            return 0

    n = clear_store(store)
    print(f"Deleted {n} record{'s' if n != 1 else ''}.")
    return 0


def _cmd_pricing(args: argparse.Namespace) -> int:
    from .models import _PRICING

    try:
        from rich.console import Console
        from rich.table import Table, box as rbox
        from rich.rule import Rule

        console = Console()
        console.print()
        console.print(Rule("[bold]Pricing Table (USD per million tokens)[/bold]", style="dim cyan"))

        t = Table(box=rbox.ROUNDED, show_header=True, header_style="bold cyan", border_style="dim")
        t.add_column("Model", style="cyan")
        t.add_column("Input", justify="right", style="dim")
        t.add_column("Output", justify="right", style="bold yellow")
        t.add_column("Cache write", justify="right", style="dim")
        t.add_column("Cache read", justify="right", style="dim green")

        for model, p in sorted(_PRICING.items()):
            t.add_row(
                model,
                f"${p['input']:.2f}",
                f"${p['output']:.2f}",
                f"${p['cache_write']:.4f}" if p["cache_write"] else "—",
                f"${p['cache_read']:.4f}" if p["cache_read"] else "—",
            )
        console.print(t)
        console.print("[dim]Prices per 1M tokens. Use 'tokenwatch advice' for cost reduction tips.[/dim]\n")

    except ImportError:
        print("Model                              Input    Output  Cache W  Cache R")
        for model, p in sorted(_PRICING.items()):
            print(f"{model:<35} ${p['input']:.2f}   ${p['output']:.2f}   ${p['cache_write']:.4f}  ${p['cache_read']:.4f}")
    return 0


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------

def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="tokenwatch",
        description="LLM token usage tracker, cost monitor, and optimization advisor.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
examples:
  tokenwatch log                         # show usage summary (all time)
  tokenwatch log --since today           # today only
  tokenwatch log --since week --model claude-sonnet-4-6
  tokenwatch log --format json           # JSON export
  tokenwatch log --format csv -o usage.csv
  tokenwatch log --format markdown -o report.md

  tokenwatch watch                       # live dashboard (auto-refreshes)
  tokenwatch watch --since today --interval 5

  tokenwatch advice                      # AI cost optimization suggestions
  tokenwatch advice --since week

  tokenwatch record --model claude-sonnet-4-6 \\
      --input-tokens 1500 --output-tokens 300 \\
      --label "summarize PR" --project myapp

  tokenwatch pricing                     # show pricing table

  tokenwatch clear                       # delete all records

python integration:
  from tokenwatch.tracker import log_call, AsyncTracker
  import anthropic

  # Manual logging
  log_call("claude-sonnet-4-6", input_tokens=1200, output_tokens=400, label="search")

  # Automatic async wrapping
  tracker = AsyncTracker(project="myapp")
  client = tracker.wrap(anthropic.AsyncAnthropic())
  resp = await client.messages.create(model="claude-sonnet-4-6", ...)
  print(f"Session cost: ${tracker.session_cost:.6f}")

environment:
  ANTHROPIC_API_KEY   Required for `tokenwatch advice`
  TOKENWATCH_STORE    Override default store path (~/.local/share/tokenwatch/calls.jsonl)
""",
    )
    p.add_argument("--version", action="version", version=f"tokenwatch {__version__}")
    p.add_argument(
        "--store",
        metavar="FILE",
        default=None,
        help="Path to JSONL call log (default: ~/.local/share/tokenwatch/calls.jsonl, or TOKENWATCH_STORE env var)",
    )

    sub = p.add_subparsers(dest="command", metavar="COMMAND")
    sub.required = True

    # log
    sp = sub.add_parser("log", help="Show usage summary (static)")
    sp.add_argument("--since", metavar="WHEN", help="Filter: today, yesterday, week, month, YYYY-MM-DD, N days")
    sp.add_argument("--model", metavar="MODEL", help="Filter by model")
    sp.add_argument("--project", metavar="PROJECT", help="Filter by project")
    sp.add_argument("--format", "-f", choices=["table", "json", "csv", "markdown"], default="table")
    sp.add_argument("--output", "-o", metavar="FILE", help="Write output to FILE")
    sp.set_defaults(func=_cmd_log)

    # watch
    sp = sub.add_parser("watch", help="Live-updating dashboard (Ctrl-C to quit)")
    sp.add_argument("--since", metavar="WHEN", help="Filter by time window")
    sp.add_argument("--model", metavar="MODEL", help="Filter by model")
    sp.add_argument("--project", metavar="PROJECT", help="Filter by project")
    sp.add_argument("--interval", type=float, default=3.0, metavar="SECS", help="Refresh interval in seconds (default: 3)")
    sp.set_defaults(func=_cmd_watch)

    # advice
    sp = sub.add_parser("advice", help="AI cost optimization advice (requires ANTHROPIC_API_KEY)")
    sp.add_argument("--since", metavar="WHEN", help="Filter by time window")
    sp.add_argument("--model", metavar="MODEL", help="Filter by model")
    sp.add_argument("--project", metavar="PROJECT", help="Filter by project")
    sp.add_argument(
        "--ai-model",
        metavar="MODEL",
        default="claude-haiku-4-5-20251001",
        help="Claude model to use for advice generation (default: claude-haiku-4-5-20251001)",
    )
    sp.set_defaults(func=_cmd_advice)

    # record (manual log)
    sp = sub.add_parser("record", help="Manually log a single API call")
    sp.add_argument("--model", required=True, metavar="MODEL", help="Model name (e.g. claude-sonnet-4-6)")
    sp.add_argument("--input-tokens", type=int, required=True, metavar="N", help="Input token count")
    sp.add_argument("--output-tokens", type=int, required=True, metavar="N", help="Output token count")
    sp.add_argument("--cache-write", type=int, default=0, metavar="N", help="Cache write tokens")
    sp.add_argument("--cache-read", type=int, default=0, metavar="N", help="Cache read tokens")
    sp.add_argument("--label", metavar="TEXT", help="Optional label / description")
    sp.add_argument("--project", metavar="PROJECT", help="Optional project name")
    sp.set_defaults(func=_cmd_log_call)

    # pricing
    sp = sub.add_parser("pricing", help="Show pricing table for all known models")
    sp.set_defaults(func=_cmd_pricing)

    # clear
    sp = sub.add_parser("clear", help="Delete all call records")
    sp.add_argument("--yes", "-y", action="store_true", help="Skip confirmation")
    sp.set_defaults(func=_cmd_clear)

    return p


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    import os
    # Support TOKENWATCH_STORE env var
    env_store = os.environ.get("TOKENWATCH_STORE")

    parser = _build_parser()
    args = parser.parse_args(argv)

    if env_store and not args.store:
        args.store = env_store

    try:
        return args.func(args)
    except KeyboardInterrupt:
        return 130


def entry_point() -> None:
    sys.exit(main())
