"""JSON-lines storage for call records — thread-safe append-only log."""

from __future__ import annotations

import json
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator

from .models import CallRecord

_DEFAULT_PATH = Path.home() / ".local" / "share" / "tokenwatch" / "calls.jsonl"
_lock = threading.Lock()


def default_store_path() -> Path:
    return _DEFAULT_PATH


def record(
    call: CallRecord,
    store_path: Path = _DEFAULT_PATH,
) -> None:
    """Append a CallRecord to the JSONL store (thread-safe)."""
    store_path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(call.to_dict(), separators=(",", ":")) + "\n"
    with _lock:
        with open(store_path, "a", encoding="utf-8") as fh:
            fh.write(line)


def iter_records(
    store_path: Path = _DEFAULT_PATH,
    since: datetime | None = None,
    model: str | None = None,
    project: str | None = None,
) -> Iterator[CallRecord]:
    """Yield CallRecords from the store, newest-first, with optional filters."""
    if not store_path.exists():
        return

    rows: list[dict] = []
    with open(store_path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue

    # Sort newest-first
    rows.sort(key=lambda r: r.get("timestamp", ""), reverse=True)

    for d in rows:
        try:
            cr = CallRecord.from_dict(d)
        except (TypeError, KeyError):
            continue

        if since:
            ts = datetime.fromisoformat(cr.timestamp)
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            if ts < since:
                continue
        if model and cr.model != model:
            continue
        if project and cr.project != project:
            continue

        yield cr


def load_records(
    store_path: Path = _DEFAULT_PATH,
    since: datetime | None = None,
    model: str | None = None,
    project: str | None = None,
) -> list[CallRecord]:
    return list(iter_records(store_path, since=since, model=model, project=project))


def clear_store(store_path: Path = _DEFAULT_PATH) -> int:
    """Delete all records. Returns the count that were removed."""
    if not store_path.exists():
        return 0
    lines = store_path.read_text(encoding="utf-8").splitlines()
    count = sum(1 for l in lines if l.strip())
    store_path.unlink()
    return count
