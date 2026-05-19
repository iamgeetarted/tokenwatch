# tokenwatch

**LLM token usage tracker, cost monitor, and AI optimization advisor.**

Track every Claude and OpenAI API call from the terminal. Watch costs accumulate in real-time, export usage history, and get streaming AI advice on how to cut your monthly bill.

```
$ tokenwatch watch --since today

╭──────────────── tokenwatch — today ────────────────╮
│ API calls       47                                  │
│ Total tokens    1.23M                               │
│ Input tokens    892.4k                              │
│ Output tokens   341.2k                              │
│ Cache reads     127.3k                              │
│ Cache hit rate  12.5%                               │
│ Total cost      $0.012847                           │
│ Avg cost/call   $0.000273                           │
╰─────────────────────────────────────────────────────╯

╭─────────────────────────────────────────────────────╮
│                    By Model                         │
├──────────────────────┬───┬────────┬──────┬─────────┤
│ Model                │ # │  Input │  Out │   Cost  │
├──────────────────────┼───┼────────┼──────┼─────────┤
│ claude-sonnet-4-6    │32 │ 620.1k │238.4k│$0.01153 │
│ claude-haiku-4-5-... │15 │ 272.3k │102.8k│$0.00132 │
╰──────────────────────┴───┴────────┴──────┴─────────╯

Last refresh: 14:32:07 UTC  (refresh #12)  Press Ctrl-C to quit
```

## Breakthrough Techniques

| Technique | Where |
|---|---|
| **Full async architecture** | `AsyncTracker` wraps any `anthropic.AsyncAnthropic()` client; intercepts `messages.create` and `messages.stream` to capture usage without modifying call sites |
| **Live Rich UI** | `tokenwatch watch` uses `Rich.Live` to re-render a real-time dashboard every N seconds as new calls arrive from any process writing to the shared JSONL store |
| **LLM integration** | `tokenwatch advice` streams cost-optimization recommendations from Claude Haiku, analyzing your actual usage patterns — input/output ratios, cache hit rates, model choices |
| **Structured concurrency** | `AsyncTracker` uses Python 3.11+ `asyncio` patterns with proper resource cleanup; the JSONL store is thread-safe for multi-process writes |

## Install

```bash
pip install tokenwatch                  # core (Rich only)
pip install "tokenwatch[ai]"            # + anthropic for advice command
pip install "tokenwatch[dev]"           # + pytest
```

Or from source:

```bash
git clone https://github.com/iamgeetarted/tokenwatch.git
cd tokenwatch
pip install -e ".[ai]"
```

**Requires Python 3.11+.**

## Quick Start

```bash
# Manually log a call (no API key needed)
tokenwatch record --model claude-sonnet-4-6 \
    --input-tokens 1500 --output-tokens 300 \
    --label "summarize PR" --project myapp

# Show a summary
tokenwatch log

# Live dashboard (auto-refreshes every 3s)
tokenwatch watch

# AI cost advice (needs ANTHROPIC_API_KEY)
export ANTHROPIC_API_KEY=sk-ant-...
tokenwatch advice
```

## Commands

### `tokenwatch log [--since WHEN] [--model MODEL] [--format table|json|csv|markdown]`

Show a static usage summary. `--since` accepts: `today`, `yesterday`, `week`, `month`, `YYYY-MM-DD`, or `N days`.

```bash
tokenwatch log
tokenwatch log --since week
tokenwatch log --since today --model claude-sonnet-4-6
tokenwatch log --format json
tokenwatch log --format csv -o usage.csv
tokenwatch log --format markdown -o report.md
```

**Sample output:**

```
────────────── tokenwatch — Usage Summary ──────────────────────

  API calls         47
  Total tokens      1.23M
    ↳ input         892.4k
    ↳ output        341.2k
    ↳ cache reads   127.3k
  Cache hit rate    12.5%
  Total cost        $0.012847
  Avg cost/call     $0.000273

╭──────────────────────────┬───────┬────────┬────────┬───────┬───────────┬─────────╮
│ Model                    │ Calls │  Input │ Output │ Cache↗│ Cost (USD)│ % total │
├──────────────────────────┼───────┼────────┼────────┼───────┼───────────┼─────────┤
│ claude-sonnet-4-6        │    32 │ 620.1k │ 238.4k │ 87.2k │ $0.011530 │   89.7% │
│ claude-haiku-4-5-...     │    15 │ 272.3k │ 102.8k │ 40.1k │ $0.001317 │   10.3% │
╰──────────────────────────┴───────┴────────┴────────┴───────┴───────────┴─────────╯
```

### `tokenwatch watch [--since WHEN] [--interval SECS]`

Live dashboard that re-reads the store every `--interval` seconds. Picks up calls logged by any process — your application, CI jobs, or other terminal sessions — automatically.

```bash
tokenwatch watch                   # refresh every 3s, all time
tokenwatch watch --since today     # today only
tokenwatch watch --interval 10     # slower refresh
```

### `tokenwatch advice [--since WHEN]`

Stream AI-powered cost optimization advice. Analyzes your actual usage patterns — which models you use most, cache hit rates, input/output ratios — and gives specific, quantified recommendations.

```bash
export ANTHROPIC_API_KEY=sk-ant-...
tokenwatch advice
tokenwatch advice --since week
```

**Sample output:**

```
────────────── Cost Optimization Advice ──────────────────────

1. **Enable prompt caching** — your cache hit rate is only 12.5%.
   With ~892k input tokens/day, moving repeated system prompts to
   cache blocks could save ~$0.008/day (~$240/month) at Sonnet pricing.

2. **Route simple tasks to Haiku** — 68% of your Sonnet calls have
   output/input ratios below 0.2 (summarization, classification).
   Moving these to claude-haiku-4-5 would cut cost by ~75% for those calls.

3. **Batch short inputs** — 23 calls had <200 input tokens. Batching
   10 at a time reduces per-call overhead and improves throughput.

Estimated savings from #1 alone: ~$240/month.
```

### `tokenwatch record`

Manually log a call when you can't use `AsyncTracker`.

```bash
tokenwatch record \
  --model claude-sonnet-4-6 \
  --input-tokens 2400 \
  --output-tokens 800 \
  --cache-read 1200 \
  --label "generate test fixtures" \
  --project backend-api
```

### `tokenwatch pricing`

Show the pricing table for all known models.

```bash
tokenwatch pricing
```

```
────────── Pricing Table (USD per million tokens) ──────────────
╭──────────────────────────┬────────┬─────────┬────────────┬───────────╮
│ Model                    │  Input │  Output │ Cache write│ Cache read│
├──────────────────────────┼────────┼─────────┼────────────┼───────────┤
│ claude-haiku-4-5-...     │  $0.80 │   $4.00 │    $1.0000 │    $0.0800│
│ claude-opus-4-7          │ $15.00 │  $75.00 │   $18.7500 │    $1.5000│
│ claude-sonnet-4-6        │  $3.00 │  $15.00 │    $3.7500 │    $0.3000│
│ gpt-4o                   │  $2.50 │  $10.00 │          — │    $1.2500│
╰──────────────────────────┴────────┴─────────┴────────────┴───────────╯
```

## Python Integration

### Manual logging (sync)

```python
from tokenwatch.tracker import log_call

# Log after any API call
log_call(
    model="claude-sonnet-4-6",
    input_tokens=response.usage.input_tokens,
    output_tokens=response.usage.output_tokens,
    cache_read_tokens=response.usage.cache_read_input_tokens or 0,
    label="summarize document",
    project="my-app",
)
```

### Automatic async wrapping

```python
import asyncio
import anthropic
from tokenwatch.tracker import AsyncTracker

tracker = AsyncTracker(project="my-app")
client = tracker.wrap(anthropic.AsyncAnthropic())

async def run():
    # Use client exactly as normal — usage is captured automatically
    response = await client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=1024,
        messages=[{"role": "user", "content": "Hello!"}],
    )
    print(f"Response: {response.content[0].text}")
    print(f"Session cost so far: ${tracker.session_cost:.6f}")
    print(f"All records: {tracker.session_records}")

asyncio.run(run())
```

### Streaming with auto-capture

```python
tracker = AsyncTracker(project="pipeline")
client = tracker.wrap(anthropic.AsyncAnthropic())

async with client.messages.stream(
    model="claude-haiku-4-5-20251001",
    max_tokens=512,
    messages=[{"role": "user", "content": "Summarize this..."}],
) as stream:
    async for text in stream.text_stream:
        print(text, end="", flush=True)
# Usage is captured automatically when the stream context exits
```

## Storage

All records are stored as newline-delimited JSON at:
```
~/.local/share/tokenwatch/calls.jsonl
```

Override with `--store FILE` or the `TOKENWATCH_STORE` environment variable.

Each line is one JSON object:
```json
{"model":"claude-sonnet-4-6","input_tokens":1500,"output_tokens":300,
 "cache_write_tokens":0,"cache_read_tokens":0,"label":"summarize PR",
 "project":"myapp","timestamp":"2026-05-19T14:32:07.123456+00:00"}
```

The format is append-only — multiple processes can write concurrently without corruption (thread-safe `threading.Lock`).

## Running Tests

```bash
pip install "tokenwatch[dev]"
pytest tests/ -v
```

## License

MIT
