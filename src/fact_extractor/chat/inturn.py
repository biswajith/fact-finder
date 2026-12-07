"""The completion client the chat's writing tools (summarise, table) use: each model call is also written to the turn's log."""

from __future__ import annotations

import time

from ..llm import CallLog, ChatUsage, CompletionClient
from .log import LlmCall, TurnLog


class InTurnLog:
    """The writing tool's completion client, with each of its calls also written to the turn's log (purposes `writeup_plan` and
    `writeup_write`, or `widget_table` for a table), so the turn's calls, seconds and dollars include them. The tokens come
    from the client's own call log when it keeps one (the real one does); without one the call is logged with its seconds only."""

    def __init__(self, inner: CompletionClient, tlog: TurnLog) -> None:
        self.inner, self.tlog = inner, tlog

    async def ask(self, system: str, user: str, purpose: str = "", *, effort: str | None = None,
                  max_tokens: int | None = None) -> str:
        log = getattr(self.inner, "log", None)
        before = len(log.entries) if isinstance(log, CallLog) else 0
        started, answer, error = time.monotonic(), "", None
        try:
            answer = await self.inner.ask(system, user, purpose, effort=effort, max_tokens=max_tokens)
            return answer
        except Exception as e:
            error = f"{type(e).__name__}: {e}"[:300]
            raise
        finally:
            usage = usage_of(log, before, purpose)
            self.tlog.llm_call(LlmCall(purpose.lower() or "writeup", None, 2, 0, False, [], len(answer), time.monotonic() - started,
                                       usage, error))


def usage_of(log: object, before: int, purpose: str) -> ChatUsage | None:
    """The tokens of the call just made: the last entry of its purpose that the client's log gained since `before`."""
    if not isinstance(log, CallLog):
        return None
    mine = [e for e in log.entries[before:] if e.purpose == purpose]
    if not mine:
        return None
    u = mine[-1].usage
    return ChatUsage(u.input_tokens, u.cached_tokens, u.output_tokens, mine[-1].model, u.cache_write_tokens or None)
