"""A record of every model call: what it was for, its tokens, its time, its error and its cost.

Extraction reports, the chat log and summary rebuilds all write one, so the cost of a summary rebuild is no
longer invisible. The log is plain data; `Logged` wraps any client so each call is recorded, a call cut off by a
timeout or a stop included.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from ..domain.usage import Usage
from .cost import cost
from .errors import CallFailed, RateLimited
from .types import LLMClient, Request, Response


@dataclass(frozen=True)
class CallEntry:
    purpose: str
    model: str
    usage: Usage
    seconds: float
    error: str = ""
    cost_usd: float | None = None


@dataclass
class CallLog:
    entries: list[CallEntry] = field(default_factory=list)

    def record(self, purpose: str, model: str, usage: Usage, *, seconds: float, error: str = "") -> CallEntry:
        entry = CallEntry(purpose, model, usage, round(seconds, 3), error[:300], cost(usage, model))
        self.entries.append(entry)
        return entry

    def total_cost(self) -> float:
        """Dollars over the calls with a known price."""
        return round(sum(e.cost_usd or 0.0 for e in self.entries), 8)

    def totals(self) -> Usage:
        return Usage(
            sum(e.usage.input_tokens for e in self.entries),
            sum(e.usage.cached_tokens for e in self.entries),
            sum(e.usage.output_tokens for e in self.entries),
            sum(e.usage.cache_write_tokens for e in self.entries),
        )

    def failed(self) -> list[CallEntry]:
        return [e for e in self.entries if e.error]


class Logged:
    """An `LLMClient` that records each call of the client it wraps in a CallLog."""

    def __init__(self, client: LLMClient, log: CallLog, *, model: str, purpose: Callable[[Request], str]) -> None:
        self._client, self._log, self._model, self._purpose = client, log, model, purpose

    async def complete(self, request: Request, on_text: Callable[[str], None]) -> Response:
        started = time.monotonic()
        purpose = self._purpose(request)
        try:
            response = await self._client.complete(request, on_text)
        except (CallFailed, RateLimited) as e:
            self._log.record(purpose, self._model, Usage(), seconds=time.monotonic() - started, error=f"{type(e).__name__}: {e}")
            raise
        except asyncio.CancelledError:
            self._log.record(purpose, self._model, Usage(), seconds=time.monotonic() - started,
                             error="cancelled: timed out or stopped before the model answered")
            raise
        self._log.record(purpose, self._model, response.usage, seconds=time.monotonic() - started)
        return response
