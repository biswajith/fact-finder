"""The chat session log: what happened in every turn, for review and for measuring cost.

One file for each chat session (`sessions.py`). Every event carries the session id, the turn id (one for each customer
message) and a sequence number:

    user_message     the customer's text
    route            how the message was planned: a new plan (forced), or the answer to a plan that waited (plan)
    feedback         the judge's verdict on the customer's reply to a plan, with its Decisions call
    plan             the plan shown or carried out and its status
    llm_call         one chat-model call: purpose, round, tools offered and allowed, the tool calls it asked for (arguments
                     clipped), tokens (input, cached, output) and seconds
    consistency_check  one check of an added or edited fact against its neighbours
    tool             one tool run: name, arguments, ok, a short summary, seconds
    assistant_message  the reply's text
    turn_end         totals for the turn (calls, tokens, seconds, estimated dollars) and any error

`cost_usd` on llm_call, on a Decisions `call` and in the totals is an estimate from `llm.cost` at the prices of the day it was
logged; it is absent for a model with no known price. Writing the log never stops the chat: a failed write is counted, not
raised.
"""

from __future__ import annotations

import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Protocol

from ..domain.records import Rec, sub, text
from ..domain.types import Json
from ..ledger import entries
from ..llm import ChatUsage
from ..llm.cost import CHAT, DECISIONS, estimate

USD_DIGITS = 8  # costs are fractions of a cent: keep them exact enough to sum


class EventSink(Protocol):
    """Where a turn's events are written (the chat store of the bid)."""

    def append_events(self, sid: str, events: list[Rec]) -> None: ...


@dataclass
class LlmCall:
    """One call of the chat model, as the log records it."""

    purpose: str
    round_no: int | None
    messages: int
    tools_offered: int
    tools_allowed: bool
    tool_calls: list[Json]
    text_chars: int
    seconds: float
    usage: ChatUsage | None = None
    error: str | None = None
    extra: Rec = field(default_factory=dict)


class TurnLog:
    """The events of one customer message."""

    def __init__(self, sink: EventSink, session_id: str) -> None:
        self.sink = sink
        self.session_id = session_id
        self.turn_id = entries.new_id("t_", 10)
        self.started = time.monotonic()
        self.seq = 0
        self.totals: dict[str, float] = {}
        self.write_errors = 0

    def _add(self, key: str, value: float) -> None:
        self.totals[key] = self.totals.get(key, 0) + value

    def log(self, event: str, **fields: Json) -> None:
        self.seq += 1
        entry: Rec = {"at": entries.now(), "session_id": self.session_id, "turn_id": self.turn_id, "seq": self.seq,
                      "event": event, **fields}
        try:
            self.sink.append_events(self.session_id, [entry])
        except Exception:  # the log must never break the chat
            self.write_errors += 1

    def _tokens(self, usage: ChatUsage | None) -> Rec:
        if usage is None:
            return {}
        tokens: Rec = {"input_tokens": usage.input_tokens, "cached_tokens": usage.cached_tokens, "output_tokens": usage.output_tokens}
        for k, v in tokens.items():
            self._add(k, v if isinstance(v, int) else 0)
        return tokens

    def _priced(self, usage: ChatUsage | None) -> Rec:
        if usage is None or not usage.model:
            return {}
        out: Rec = {"model": usage.model}
        usd = estimate(CHAT, usage.model, usage.input_tokens, cached_tokens=usage.cached_tokens, output_tokens=usage.output_tokens)
        if usd is not None:
            out["cost_usd"] = round(usd, USD_DIGITS)
            self._add("llm_cost_usd", usd)
            self._add("cost_usd", usd)
        return out

    def llm_call(self, c: LlmCall) -> None:
        tokens = self._tokens(c.usage)
        self._add("llm_calls", 1)
        self._add("llm_seconds", c.seconds)
        fields: Rec = {"purpose": c.purpose, "round": c.round_no, "messages": c.messages, "tools_offered": c.tools_offered,
                       "tools_allowed": c.tools_allowed, "tool_calls": c.tool_calls, "text_chars": c.text_chars,
                       "seconds": round(c.seconds, 3), **tokens, **self._priced(c.usage)}
        if c.error:
            fields["error"] = c.error
        self.log("llm_call", **{**fields, **c.extra})

    def decisions_call(self, call: Rec | None) -> Rec | None:
        """Count a Decisions API call (`call` as the judge or the checker reported it) and return it for the event."""
        if not call:
            return None
        self._add("decisions_calls", 1)
        self._add("decisions_input_tokens", _number(call.get("input_tokens")))
        self._add("decisions_seconds", _number(call.get("seconds")))
        usd = estimate(DECISIONS, text(call, "model"), _count(call.get("input_tokens")))
        if usd is not None:
            call = {**call, "cost_usd": round(usd, USD_DIGITS)}
            self._add("decisions_cost_usd", usd)
            self._add("cost_usd", usd)
        return call

    def tool(self, *, name: str, round_no: int, args: Json, ok: bool, summary: str, seconds: float) -> None:
        self._add("tool_calls", 1)
        self.log("tool", name=name, round=round_no, args=args, ok=ok, summary=summary, seconds=round(seconds, 3))

    def end(self, error: str | None) -> None:
        totals: Rec = {k: (round(v, USD_DIGITS if k.endswith("_usd") else 3) if isinstance(v, float) else v)
                       for k, v in self.totals.items()}
        totals["seconds"] = round(time.monotonic() - self.started, 3)
        fields: Rec = {"totals": totals}
        if error:
            fields["error"] = error
        if self.write_errors:
            fields["write_errors"] = self.write_errors
        self.log("turn_end", **fields)


def _number(value: Json) -> float:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0.0


def _count(value: Json) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


# --- events logged before costs were, priced when read ----------------------------------------------------


def _price_llm_call(e: Rec) -> float | None:
    """The estimated dollars of an llm_call event (priced into `e` when it has none)."""
    usd = e.get("cost_usd")
    if isinstance(usd, (int, float)):
        return float(usd)
    est = estimate(CHAT, text(e, "model"), _count(e.get("input_tokens")), cached_tokens=_count(e.get("cached_tokens")),
                   output_tokens=_count(e.get("output_tokens")))
    if est is not None:
        e["cost_usd"] = round(est, USD_DIGITS)
    return est


def _price_decisions(e: Rec) -> float | None:
    call = sub(e, "call")
    if not call:
        return None
    usd = call.get("cost_usd")
    if isinstance(usd, (int, float)):
        return float(usd)
    est = estimate(DECISIONS, text(call, "model"), _count(call.get("input_tokens")))
    if est is not None:
        e["call"] = {**call, "cost_usd": round(est, USD_DIGITS)}
    return est


def fill_costs(events: Sequence[Rec]) -> list[Rec]:
    """Price session log events written before costs were logged, from the model and token counts they kept, at today's
    prices. Events that already have a cost keep it. A turn_end whose cost is added here is marked `cost_added_later`."""
    llm: dict[str, float] = {}
    dec: dict[str, float] = {}
    priced: set[str] = set()
    out: list[Rec] = []
    for original in events:
        e: Rec = dict(original)
        turn = text(e, "turn_id")
        for found, sums in ((_price_llm_call(e) if e.get("event") == "llm_call" else None, llm), (_price_decisions(e), dec)):
            if found is not None:
                sums[turn] = sums.get(turn, 0) + found
                priced.add(turn)
        totals = sub(e, "totals")
        if e.get("event") == "turn_end" and isinstance(e.get("totals"), dict) and "cost_usd" not in totals and turn in priced:
            a, b = llm.get(turn, 0.0), dec.get(turn, 0.0)
            e["totals"] = {**totals, "llm_cost_usd": round(a, USD_DIGITS), "decisions_cost_usd": round(b, USD_DIGITS),
                           "cost_usd": round(a + b, USD_DIGITS)}
            e["cost_added_later"] = True
        out.append(e)
    return out
