"""One message to the Bids-page chat, from the user's words to the stored answer.

    store the message ──> no bid in context ──> portfolio (`list_bids`, then the answer)
                     └──> bids in context ──> lookups in each bid, in order ──> one combined answer
    ──> clean the markers ──> store the answer ──> `done`

The chat only reads. A request to change something is answered by the prompt with "Open <name> to change this" and an
`[[open:BID]]` line. The stream has the bid chat's event shapes (`text`, `tool`, `progress`, `error`, `done`; docs/WEB_UI.md section 4),
so the page reads it with the same code; a `tool` event also names its `bid`. A failure is shown, kept in the reply, and the stream
still ends with `done` (DECISIONS 9.6, 9.7)."""

from __future__ import annotations

import hashlib
from collections.abc import AsyncIterator, Sequence

from ...domain.records import Rec
from ...llm import ModelUnavailable
from ...settings import Settings
from ..log import TurnLog
from ..turn import message
from .agent import HomeAgent
from .blocks import clean_home
from .combine import COMBINE, HOME_SYSTEM, combine
from .history import home_history
from .lookups import Found, look_in
from .outputs import stored_outputs
from .portfolio import portfolio
from .state import HomeTurn

MAX_CONTEXT = 5  # bids one conversation may hold


def _key() -> str:
    """One key for every call of the page's chat, so they share a prompt cache; it changes with the prompts."""
    return "fxhome-" + hashlib.sha256((HOME_SYSTEM + COMBINE).encode()).hexdigest()[:24]


def _begin(agent: HomeAgent, text: str, ids: list[str], *, acting_as: str) -> HomeTurn:
    """Store the user's message first (a dropped connection loses nothing) and set the turn up."""
    store = agent.store
    history = home_history(store.messages(), ids)
    tlog = TurnLog(store, store.session())
    t = HomeTurn(agent, tlog, text, ids, history, _key(), (agent.settings or Settings.load()).compose_effort,
                 {"session_id": tlog.session_id, "turn_id": tlog.turn_id}, acting_as=acting_as)
    store.append_message({**message("user", text), **t.ids, "context": [*ids]})
    tlog.log("user_message", text=text, context=[*ids], acting_as=acting_as)
    return t


async def _answer(t: HomeTurn) -> AsyncIterator[Rec]:
    """The events of the answer: the lookups in each bid and the combined answer, or the portfolio's."""
    if not t.context:
        async for event in portfolio(t):
            yield event
        return
    names = {b.bid_id: b.name for b in t.agent.all_bids()}
    found = [Found(bid_id, names.get(bid_id, bid_id)) for bid_id in t.context]
    for f in found:
        async for event in look_in(t, f):
            yield event
        t.seen[f.bid_id] = {str(x["fact_id"]) for x in t.agent.ledger_of(f.bid_id).state().visible()}
        t.outputs[f.bid_id] = stored_outputs(t.agent.ledger_of(f.bid_id).bid.paths)
    async for event in combine(t, found):
        yield event


async def _stream(t: HomeTurn) -> AsyncIterator[Rec]:
    """The answer's events, kept as the reply will have them; a failure is an `error` event and ends the answer."""
    try:
        async for event in _answer(t):
            if event["type"] == "text":
                t.said.append(str(event["delta"]))
            elif event["type"] == "tool":
                t.steps.append({k: event[k] for k in ("name", "label", "ok", "bid") if k in event})
            yield event
    except Exception as e:  # the stream must still end with `done`
        t.error = str(e) if isinstance(e, ModelUnavailable) else f"{type(e).__name__}: {e}"
        yield {"type": "error", "message": t.error}


def _finish(t: HomeTurn) -> Rec:
    """Clean the answer, store it, close the log; the `done` event."""
    known = t.context or [b.bid_id for b in t.agent.all_bids()]
    answer = clean_home("".join(t.said), t.seen, known, outputs=t.outputs) if t.said else ""
    reply: Rec = {**message("assistant", answer or t.error, tools=[*t.steps]), **t.ids, "context": [*t.context]}
    try:
        t.agent.store.append_message(reply)
    except Exception:  # the log must never break the chat
        t.tlog.write_errors += 1
    t.tlog.log("assistant_message", text=reply["text"], tools=len(t.steps), context=[*t.context])
    t.tlog.end(t.error or None)
    return {"type": "done", "message": reply}


async def home_chat(agent: HomeAgent, text: str, context: Sequence[str], *, acting_as: str = "") -> AsyncIterator[Rec]:
    """Handle one message of the Bids page, with `context` the IDs of the bids it is about (0 to `MAX_CONTEXT`, each once, which the
    caller checked). Yields the stream events; the last is always `done`."""
    ids = [*dict.fromkeys(context)]
    try:
        t = _begin(agent, text, ids, acting_as=acting_as)
    except Exception as e:  # not even the message could be kept: say so, and end the stream
        error = f"{type(e).__name__}: {e}"
        yield {"type": "error", "message": error}
        yield {"type": "done", "message": {**message("assistant", error), "context": [*ids]}}
        return
    async for event in _stream(t):
        yield event
    yield _finish(t)
