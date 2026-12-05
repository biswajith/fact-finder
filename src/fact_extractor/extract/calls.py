"""One executor for every model call of a document: the warm-up, the parallelism, the coverage re-ask, the
status of each call, and the call log. No call raises: a call that fails gives an empty answer and the status
`failed`, so one lost call never costs the run (its units get one vote fewer).

- Warm-up: the first call goes alone until its first streamed token (or `warmup_timeout`), so the document is in
  the provider's cache before the rest are sent. Then up to `max_parallel` calls run at once.
- Coverage: a call says which units it must answer. An answer that covers fewer is asked once more, and the
  fuller answer is kept; still short, the call is `incomplete`. A call that only lacks its END line is not
  asked again (two statement calls did that on Durham, and the second answer was the same).
- Rate limits and errors are retried by `llm.retry`, the one retry policy.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Literal

from ..domain.types import Json
from ..domain.usage import Usage
from ..llm import CallFailed, CallLog, LLMClient, Logged, Request, Response, RetryPolicy, call_with_retry, purpose_of
from .config import Config

CallStatus = Literal["ok", "retried", "incomplete", "partial", "failed"]
_NO_LIMIT = 1e9  # the retry policy's own timeout: the executor times only the send, not the wait for a slot

Cover = Callable[[str, Sequence[str]], int]  # how many of the units an answer covers


def ends(spec: CallSpec, text: str) -> bool:
    """Whether the answer ends as the task asked: with an END line, or, for a JSON answer, with nothing more to write."""
    return spec.schema is not None or has_end(text)


def has_end(text: str) -> bool:
    """The END line every label and statement task asks for as its last line."""
    return any(ln.strip().upper().startswith("END|") for ln in text.splitlines())


@dataclass(frozen=True)
class CallSpec:
    """One planned call: what it is for, what it asks, and which units it must answer."""

    purpose: str  # LABEL1#2, STATE3, CHECK, XREF: the name in the report and the call log
    kind: str  # label, state, check, xref, relate, rules, group: the report's grouping of calls
    task: str
    max_tokens: int
    units: tuple[str, ...] = ()
    effort: str = "low"
    cover: Cover | None = None  # None: any answer is complete
    system: str | None = None  # a call about something other than the document: its own system prompt, no document
    schema: dict[str, object] | None = None  # the answer is JSON that follows this schema: it has no END line


@dataclass
class CallRecord:
    """What happened on one call, for the run report."""

    name: str
    kind: str
    status: CallStatus = "ok"
    seconds: float = 0.0  # wall time for the call, queueing and retries included
    queue_seconds: float = 0.0  # waiting for a free slot under the concurrency limit
    ttft_seconds: float | None = None  # last attempt: request sent to first text
    model_seconds: float = 0.0  # last attempt: request sent to last text
    usage: Usage = field(default_factory=Usage)
    lines: int = 0
    retries: int = 0
    log: list[str] = field(default_factory=list)
    output: str = ""  # raw model text, for debugging

    def to_json(self) -> dict[str, Json]:
        usage: dict[str, Json] = {"input_tokens": self.usage.input_tokens, "cached_tokens": self.usage.cached_tokens,
                                  "output_tokens": self.usage.output_tokens}
        if self.usage.cache_write_tokens:  # only a provider with cache writes (Anthropic) has the key
            usage["cache_write_tokens"] = self.usage.cache_write_tokens
        return {
            "name": self.name, "kind": self.kind, "status": self.status, "seconds": self.seconds,
            "queue_seconds": self.queue_seconds, "ttft_seconds": self.ttft_seconds, "model_seconds": self.model_seconds,
            "usage": usage,
            "lines": self.lines, "retries": self.retries, "log": list(self.log), "output": self.output,
        }


@dataclass(frozen=True)
class CallResult:
    text: str  # "" when the call failed
    record: CallRecord


@dataclass
class _Sent:
    """One answer, with the number of units it covers."""

    response: Response
    covered: int


class Executor:
    """Runs the calls of one document (or one bid) on one cached prefix: `system` and `document`."""

    def __init__(self, client: LLMClient, cfg: Config, *, system: str, document: str, cache_key: str | None = None,
                 model: str = "", log: CallLog | None = None) -> None:
        self.client: LLMClient = Logged(client, log, model=model, purpose=purpose_of) if log is not None else client
        self.cfg = cfg
        self.system, self.document, self.cache_key = system, document, cache_key
        self.records: list[CallRecord] = []
        self._slots = asyncio.Semaphore(cfg.max_parallel)
        self._policy = RetryPolicy(cfg.rate_limit_retries, cfg.backoff_base, 1, _NO_LIMIT)

    async def run_round(self, specs: Sequence[CallSpec]) -> list[CallResult]:
        """Every spec, in the order given: the first alone until it streams, then the rest at once."""
        if not specs:
            return []
        started = asyncio.Event()
        first = asyncio.create_task(self.run(specs[0], started))
        try:
            await asyncio.wait_for(started.wait(), self.cfg.warmup_timeout)
        except asyncio.TimeoutError:
            pass
        rest = [asyncio.create_task(self.run(s)) for s in specs[1:]]
        return list(await asyncio.gather(first, *rest))

    async def run(self, spec: CallSpec, started: asyncio.Event | None = None) -> CallResult:
        """One call. `started` is set when the first text streams in, or when the call ends."""
        record = CallRecord(spec.purpose, spec.kind)
        self.records.append(record)
        t0 = time.monotonic()
        try:
            text = await self._answer(spec, record, started)
        except CallFailed as e:
            record.status = "failed"
            record.log.append(f"call failed: {e}")
            text = ""
        finally:
            record.seconds = round(time.monotonic() - t0, 3)
            if started is not None:
                started.set()
        if record.status == "ok" and record.retries:
            record.status = "retried"
        return CallResult(text, record)

    # --- one call: send, judge the coverage, ask again once, record -------------------------

    async def _answer(self, spec: CallSpec, rec: CallRecord, started: asyncio.Event | None) -> str:
        first = await self._send(spec, rec, started)
        if self._short(spec, first):
            rec.retries += 1
            rec.log.append(f"incomplete ({self._what(spec, first)}); asking once more")
            try:
                second = await self._send(spec, rec, started)
            except CallFailed as e:  # the first answer is still worth its lines
                rec.status = "incomplete"
                rec.log.append(f"retry failed ({e}); kept the first answer, covering {first.covered} of {len(spec.units)} units")
                return self._keep(rec, first)
            best = first if first.covered > second.covered else second
            return self._finish(spec, rec, best)
        return self._finish(spec, rec, first)

    def _short(self, spec: CallSpec, sent: _Sent) -> bool:
        """Whether an answer misses units, and a second call may be worth it (a cut answer would be cut again)."""
        return spec.cover is not None and sent.covered < len(spec.units) and not sent.response.truncated

    def _what(self, spec: CallSpec, sent: _Sent) -> str:
        end = "" if ends(spec, sent.response.text) else ", no END line"
        return f"answered {sent.covered} of {len(spec.units)} units{end}"

    def _finish(self, spec: CallSpec, rec: CallRecord, sent: _Sent) -> str:
        response = sent.response
        if spec.cover is not None and not response.truncated:
            if sent.covered < len(spec.units):
                rec.status = "incomplete"
                rec.log.append(f"still incomplete after one retry; kept the answer covering {sent.covered} of {len(spec.units)} units")
            elif not ends(spec, response.text):
                rec.log.append("every unit answered, but no END line")
        if response.truncated:
            rec.status = "partial"
            rec.log.append("output cut at the token cap; kept the lines written")
        return self._keep(rec, sent)

    def _keep(self, rec: CallRecord, sent: _Sent) -> str:
        rec.usage, rec.output = sent.response.usage, sent.response.text
        rec.lines = sum(1 for ln in sent.response.text.splitlines() if ln.strip())
        return sent.response.text

    # --- one send: wait for a slot, stream, retry rate limits and errors --------------------

    def _request(self, spec: CallSpec) -> Request:
        if spec.system is not None:  # a call about the facts, not the document: nothing to cache, nothing to attach
            return Request(spec.system, "", spec.task, spec.effort, spec.max_tokens)
        return Request(self.system, self.document, spec.task, spec.effort, spec.max_tokens, self.cache_key, spec.schema)

    async def _send(self, spec: CallSpec, rec: CallRecord, started: asyncio.Event | None) -> _Sent:
        request = self._request(spec)
        streamed: list[float] = []
        began: list[float] = []
        attempts = 0

        def on_text(_: str) -> None:
            if not streamed:
                streamed.append(time.monotonic())
            if started is not None:
                started.set()

        async def attempt() -> Response:
            nonlocal attempts
            attempts += 1
            q0 = time.monotonic()
            async with self._slots:
                rec.queue_seconds += time.monotonic() - q0
                streamed.clear()
                began[:] = [time.monotonic()]
                return await asyncio.wait_for(self.client.complete(request, on_text), self.cfg.call_timeout)

        try:
            outcome = await call_with_retry(attempt, self._policy, on_retry=rec.log.append)
        except CallFailed:
            rec.retries += attempts  # every attempt failed
            raise
        rec.retries += attempts - 1
        rec.model_seconds = round(time.monotonic() - began[0], 3)
        if streamed:
            rec.ttft_seconds = round(streamed[0] - began[0], 3)
        text = outcome.value.text
        covered = spec.cover(text, spec.units) if spec.cover is not None else len(spec.units)
        return _Sent(outcome.value, covered)


async def ask(client: LLMClient, request: Request, *, timeout: float = 60.0, log: CallLog | None = None,
              model: str = "") -> str | None:
    """One small call outside the rounds (WHO, speakers, CLASSIFY): retried by `llm.retry`; None when it fails."""
    sender: LLMClient = Logged(client, log, model=model, purpose=purpose_of) if log is not None else client

    async def attempt() -> Response:
        return await sender.complete(request, lambda _t: None)

    try:
        return (await call_with_retry(attempt, RetryPolicy(timeout=timeout))).value.text
    except CallFailed:
        return None
