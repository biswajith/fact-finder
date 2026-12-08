"""Writing the Overview widgets of every bid (docs/overview-widgets-proposal.md).

A widget is written with the chat's write-up pipeline (plan, check, write: DECISIONS 9.36), or as a table (`table.py`,
one row for each item, each row checked), from the facts its scope selects. What was written is kept with a fingerprint
of those facts and the definition's version: either changing makes it out of date. Widgets are written one at a time for each bid, in the background; a failed write keeps what was
written before and records the error. A widget pinned from the chat keeps the write-up, chart or table it was pinned with.
A draft can be tried before it is added or saved: it is written once, and kept as what was written if the widget is then
made from the same words and facts. No FastAPI import here.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass, field

from ..bid.manifest import Bid
from ..bid.stored import units_by_no
from ..domain.records import Rec, number, strs, sub, text
from ..domain.types import Json
from ..ledger import BadRequest, Ledger, NotFound, State
from ..llm import CompletionClient, ModelUnavailable
from . import widgets as w
from .fingerprint import changes, input_hash
from .table import write_table
from .writeup import Ask, write_up


@dataclass
class _Queue:
    queued: list[str] = field(default_factory=list)
    running: str | None = None
    task: asyncio.Task[None] | None = None


_TRIES_KEPT = 100  # trial write-ups remembered, newest last; one older than these is written again when its widget is made


def _fingerprint(state: State, facts: Sequence[Rec]) -> str:
    return input_hash(facts, changes(state, facts))


def _tried_as(about: str, scope: Rec, *, form: Rec, fingerprint: str) -> str:
    """What a try was written from: what it asks for, the facts it uses, how it is drawn, and those facts as they were."""
    shape = [text(form, "shape"), strs(form, "columns")]
    return hashlib.sha1(json.dumps([about.strip(), scope, shape, fingerprint], sort_keys=True).encode()).hexdigest()


def _form(d: Rec) -> Rec:
    return {"shape": text(d, "shape", "writeup"), "columns": w.columns_of(d.get("columns"))}


class WidgetService:
    """The widgets of every bid: what each shows now, and writing them. One background task for each bid."""

    def __init__(self, model: CompletionClient) -> None:
        self.model = model
        self._queues: dict[str, _Queue] = {}
        self._tries: dict[str, str] = {}  # trial write-up ID -> what it was written from (_tried_as)

    def _queue(self, bid: Bid) -> _Queue:
        return self._queues.setdefault(str(bid.paths.folder), _Queue())

    # --- reading -----------------------------------------------------------------------------------

    def _view(self, d: Rec, state: State, *, written: Rec, queue: _Queue, counted: Rec | None = None) -> Rec:
        facts = w.select(sub(d, "scope"), state.facts)
        has = bool(text(written, "writeup_id") or text(written, "table_id") or text(written, "chart_id"))
        stale = has and (text(written, "input_hash") != _fingerprint(state, facts) or number(written, "version", 1) != number(d, "version", 1))
        error = written.get("error")
        return {
            **d, "columns": w.columns_of(d.get("columns")), "writeup_id": text(written, "writeup_id"), "table_id": text(written, "table_id"),
            "chart_id": text(written, "chart_id"),
            "generated_at": text(written, "generated_at"), "stale": stale, "error": error if isinstance(error, str) else None,
            "writing": text(d, "id") in queue.queued or queue.running == text(d, "id"),
            "fact_count": len(facts), "sources": w.sources(facts),
            "planned": text(d, "planned"), "changes": counted if text(d, "shape") == "changes" else None,
        }

    def view(self, ledger: Ledger) -> list[Rec]:
        state, bid = ledger.state(), ledger.bid
        written = sub(w.read_bid(bid), "written")
        queue = self._queue(bid)
        defs = w.on_bid(bid)
        counted = w.changes_counts(ledger.document_changes()) if any(text(d, "shape") == "changes" for d in defs) else None
        return [self._view(d, state, written=sub(written, text(d, "id")), queue=queue, counted=counted) for d in defs]

    def one(self, ledger: Ledger, widget_id: str) -> Rec:
        found = next((v for v in self.view(ledger) if text(v, "id") == widget_id), None)
        if found is None:
            raise NotFound(f"no widget {widget_id} on this bid")
        return found

    # --- pinning ------------------------------------------------------------------------------------

    def pin(self, ledger: Ledger, *, fields: Rec, shape: str, made: str, kept: Rec) -> Rec:
        """A widget of this bid made from a write-up, chart or table the chat stored (`kept`: its `writeup_id`, `chart_id` or
        `table_id`), written only when asked, from the facts the write-up, chart or table cites."""
        d = {**w.definition({**fields, "refresh": "by_hand"}, shape=shape, made=made),
             "pinned_from": text(kept, "writeup_id") or text(kept, "chart_id") or text(kept, "table_id")}  # the chat's block knows it is pinned
        state = ledger.state()
        facts = w.select(sub(d, "scope"), state.facts)
        w.add_own(ledger.bid, d)
        w.save_written(ledger.bid, text(d, "id"), {**kept, "input_hash": _fingerprint(state, facts), "version": 1,
                                                   "generated_at": w.now(), "error": None})
        return self.one(ledger, text(d, "id"))

    # --- trying a draft -----------------------------------------------------------------------------

    async def _written(self, ledger: Ledger, *, about: str, facts: list[Rec], form: Rec) -> Rec:
        """Write a write-up or a table now: its `writeup_id` or `table_id`, the other empty."""
        ask = Ask(about.strip(), facts, units_by_no(ledger.bid), changes(ledger.state(), facts))
        if text(form, "shape") == "table":
            return {"writeup_id": "", "table_id": text(await write_table(self.model, ledger.bid.paths, ask, columns=strs(form, "columns")), "id")}
        return {"writeup_id": text(await write_up(self.model, ledger.bid.paths, ask), "id"), "table_id": ""}

    async def attempt(self, ledger: Ledger, *, about: str, scope: Rec, form: Rec) -> Rec:
        """Write a draft once, now, without adding it: its `writeup_id` or `table_id`. Nothing on the bid changes."""
        state, scope, form = ledger.state(), w.scope_of(scope), w.checked_form(form)
        facts = w.select(scope, state.facts)
        if not about.strip():
            raise BadRequest("say what the widget should show")
        if not facts:
            raise BadRequest("no fact fits it yet: say what it should take in")
        out = await self._written(ledger, about=about, facts=facts, form=form)
        self._tries[text(out, "writeup_id") or text(out, "table_id")] = _tried_as(about, scope, form=form, fingerprint=_fingerprint(state, facts))
        while len(self._tries) > _TRIES_KEPT:
            del self._tries[next(iter(self._tries))]
        return out

    def adopt(self, ledger: Ledger, widget_id: str, tried: str) -> bool:
        """Keep a try as what was written for a widget, when the widget asks for what the try asked for, drawn the same way,
        from the same facts as they are now. False when it does not, and the widget is to be written."""
        d = w.find(ledger.bid, widget_id)
        state = ledger.state()
        facts = w.select(sub(d, "scope"), state.facts)
        fingerprint = _fingerprint(state, facts)
        if not tried or self._tries.get(tried) != _tried_as(text(d, "about"), sub(d, "scope"), form=_form(d), fingerprint=fingerprint):
            return False
        kept = {"writeup_id": "", "table_id": tried} if tried.startswith("t_") else {"writeup_id": tried, "table_id": ""}
        w.save_written(ledger.bid, widget_id, {**kept, "chart_id": "", "input_hash": fingerprint,
                                               "version": number(d, "version", 1), "generated_at": w.now(), "error": None})
        return True

    # --- scheduling (call from the event loop) -----------------------------------------------------

    def write(self, ledger: Ledger, widget_id: str) -> None:
        """Queue one widget to be written; it is written in the background."""
        d = w.find(ledger.bid, widget_id)
        if text(d, "shape") == "changes":
            raise BadRequest("the changes card is counted from what the documents changed: there is nothing to write")
        if text(d, "shape") not in w.WRITTEN:
            raise BadRequest("a pinned chart is not written again here: ask the chat to draw it again")
        queue = self._queue(ledger.bid)
        if widget_id not in queue.queued:  # one already being written is queued again: it may have started from what changed
            queue.queued.append(widget_id)
        if queue.task is None or queue.task.done():
            queue.task = asyncio.get_running_loop().create_task(self._work(ledger, queue))

    async def _work(self, ledger: Ledger, queue: _Queue) -> None:
        try:
            while queue.queued:
                queue.running = queue.queued.pop(0)
                try:
                    await self.build(ledger, queue.running)
                finally:
                    queue.running = None
        finally:
            queue.task = None

    async def wait_idle(self) -> None:
        """Return when no bid has a widget queued or being written."""
        while tasks := [q.task for q in self._queues.values() if q.task is not None and not q.task.done()]:
            await asyncio.gather(*tasks, return_exceptions=True)

    # --- writing ------------------------------------------------------------------------------------

    async def build(self, ledger: Ledger, widget_id: str) -> None:
        """Write one widget now. A failure records `error` and keeps what was written before."""
        bid = ledger.bid
        try:
            d = w.find(bid, widget_id)
        except NotFound:
            return  # taken off the bid while it waited
        if text(d, "shape") not in w.WRITTEN:
            return  # a pinned chart and the changes card are never written here
        state = ledger.state()
        facts = w.select(sub(d, "scope"), state.facts)
        try:
            if not facts:
                raise ValueError("no fact fits this widget: change what it uses")
            out = await self._written(ledger, about=text(d, "about"), facts=facts, form=_form(d))
            result: Rec = {**out, "chart_id": "", "input_hash": _fingerprint(state, facts),
                           "version": number(d, "version", 1), "generated_at": w.now(), "error": None}
        except Exception as e:  # a failed write must not kill the queue
            result = {"error": str(e) if isinstance(e, (ModelUnavailable, ValueError)) else f"{type(e).__name__}: {e}"}
        w.save_written(bid, widget_id, result)


def scope_from_cited(fact_ids: Sequence[str]) -> Rec:
    """The scope of a pinned widget: exactly the facts the write-up, chart or table cites."""
    ids: list[Json] = [*dict.fromkeys(fact_ids)]
    return w.scope_of({"fact_ids": ids})
