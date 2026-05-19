"""Async token-usage tracker — wraps httpx/anthropic calls to capture usage."""

from __future__ import annotations

import asyncio
import time
from pathlib import Path
from typing import Any, AsyncIterator

from .models import CallRecord, cost_usd
from .store import record as store_record, default_store_path


class AsyncTracker:
    """Wraps the Anthropic async client to capture token usage on every call.

    Usage::

        tracker = AsyncTracker(store_path=Path("~/.tokenwatch/calls.jsonl"))
        client = tracker.wrap(anthropic.AsyncAnthropic())

        # Use client normally — every call is automatically logged
        resp = await client.messages.create(model="claude-sonnet-4-6", ...)

    The wrapper intercepts ``messages.create`` and ``messages.stream`` to
    extract token counts from the response usage block and write a
    :class:`~tokenwatch.models.CallRecord` to the JSONL store.
    """

    def __init__(
        self,
        store_path: Path | None = None,
        project: str = "",
        label: str = "",
    ) -> None:
        self.store_path = store_path or default_store_path()
        self.project = project
        self.label = label
        self._records: list[CallRecord] = []

    def _capture(
        self,
        model: str,
        usage: Any,
        label: str = "",
    ) -> CallRecord:
        """Build and store a CallRecord from an API response usage object."""
        cr = CallRecord(
            model=model,
            input_tokens=getattr(usage, "input_tokens", 0) or 0,
            output_tokens=getattr(usage, "output_tokens", 0) or 0,
            cache_write_tokens=getattr(usage, "cache_creation_input_tokens", 0) or 0,
            cache_read_tokens=getattr(usage, "cache_read_input_tokens", 0) or 0,
            label=label or self.label,
            project=self.project,
        )
        store_record(cr, self.store_path)
        self._records.append(cr)
        return cr

    def wrap(self, client: Any) -> "_WrappedClient":
        """Return a thin proxy around *client* that logs token usage."""
        return _WrappedClient(client, self)

    @property
    def session_records(self) -> list[CallRecord]:
        """All CallRecords captured in this tracker session."""
        return list(self._records)

    @property
    def session_cost(self) -> float:
        """Total USD cost for this tracker session."""
        return sum(r.cost for r in self._records)


class _WrappedMessages:
    """Proxy for ``client.messages`` that captures usage after each call."""

    def __init__(self, messages: Any, tracker: AsyncTracker) -> None:
        self._messages = messages
        self._tracker = tracker

    async def create(self, **kwargs: Any) -> Any:
        model = kwargs.get("model", "unknown")
        resp = await self._messages.create(**kwargs)
        if hasattr(resp, "usage"):
            self._tracker._capture(model, resp.usage)
        return resp

    def stream(self, **kwargs: Any) -> "_WrappedStream":
        return _WrappedStream(self._messages, kwargs, self._tracker)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._messages, name)


class _WrappedStream:
    """Async context manager proxy for ``client.messages.stream``."""

    def __init__(self, messages: Any, kwargs: dict, tracker: AsyncTracker) -> None:
        self._messages = messages
        self._kwargs = kwargs
        self._tracker = tracker
        self._stream: Any = None

    async def __aenter__(self) -> "_WrappedStream":
        self._stream = await self._messages.stream(**self._kwargs).__aenter__()
        return self

    async def __aexit__(self, *exc: Any) -> None:
        if self._stream is not None:
            await self._stream.__aexit__(*exc)
            # Capture usage from the completed stream
            model = self._kwargs.get("model", "unknown")
            try:
                usage = self._stream.get_final_message().usage
                self._tracker._capture(model, usage)
            except Exception:
                pass

    @property
    def text_stream(self) -> AsyncIterator[str]:
        return self._stream.text_stream

    def __getattr__(self, name: str) -> Any:
        return getattr(self._stream, name)


class _WrappedClient:
    """Thin proxy around an Anthropic async client that logs usage."""

    def __init__(self, client: Any, tracker: AsyncTracker) -> None:
        self._client = client
        self._tracker = tracker
        self.messages = _WrappedMessages(client.messages, tracker)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._client, name)


# ---------------------------------------------------------------------------
# Convenience: log a call manually (for sync code or custom integration)
# ---------------------------------------------------------------------------

def log_call(
    model: str,
    input_tokens: int,
    output_tokens: int,
    cache_write_tokens: int = 0,
    cache_read_tokens: int = 0,
    label: str = "",
    project: str = "",
    store_path: Path | None = None,
) -> CallRecord:
    """Manually log a call to the store. Use when you can't use AsyncTracker."""
    cr = CallRecord(
        model=model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cache_write_tokens=cache_write_tokens,
        cache_read_tokens=cache_read_tokens,
        label=label,
        project=project,
    )
    store_record(cr, store_path or default_store_path())
    return cr
