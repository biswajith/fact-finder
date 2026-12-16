"""The card runner: writes the Overview's cards, one headless chat turn each (docs/archive/plan-f-items.md, F8).

`queue(bid, card_ids, reason)` is the one way a card gets written: after a read, added, accepted, asked, facts or documents changed,
prompt edited, by hand. A run is one `HeadlessTurn` with the card's prompt (or the bid's own wording of a system card) as the
message and `CARD_TOOLS` offered; when it ends the answer's cited facts and unchecked figures are worked out (`card_cites`), the
staleness hash made (`summaries/answer_hash.py`) and a `CardResult` saved (`summaries/card_results.py`). The outline card is a mirror
and is refused: it is drawn by code and never written.

Limits: three cards at once for a bid, `Settings.card_slots` (six) across bids. The first card of a batch runs alone until its first
model call returns, so the rest start on the prompt prefix it cached. A card is stale when its answer hash now differs from the stored
one (`stale_cards`); `notify_change` (called wherever the bid's facts or conflicts change) re-queues them once the bid has been quiet
for `DEBOUNCE_SECONDS`. Given a Decisions client, the same quiet pass also asks which written cards the facts the team added since belong in
(`card_new_facts`) and queues those for `facts_added`. Nothing runs on open.

Queued and running states, and the events of each running card (so a page that joins late sees what it missed), live only here, in
memory; a restart loses them. Everything is called on one event loop: the server's, or the CLI's. Each state change is logged at
INFO as `card bid= card= reason= state=` on the `fact_extractor.cards` logger (`log_to_stderr` makes it print).
No FastAPI import here.
"""

from __future__ import annotations

import asyncio
import logging
import secrets
import sys
from collections.abc import AsyncIterator, Callable, Iterable
from dataclasses import dataclass, field, replace
from typing import Final

from ..bid.manifest import Bid, stamp
from ..domain.records import Rec, text
from ..ledger import BadRequest, Ledger
from ..llm import DecisionsClient
from ..settings import DEFAULT_CARD_SLOTS
from ..summaries.answer_hash import inputs_for
from ..summaries.card_defs import CardDef
from ..summaries.card_results import CardResult, cards_of, log_file, read_all, save_result
from ..summaries.planner import settle
from .agent import Agent
from . import card_new_facts
from .card_cites import card_cites
from .card_state import DONE, FAILED, QUEUED, RUNNING, STALE, Freshness, document_marks, facts_by_id, freshness
from .headless import HeadlessResult, HeadlessSpec, HeadlessTurn, RunLog, bid_contents
from .prompt import CARD_TURN, system_prompt

log = logging.getLogger("fact_extractor.cards")
PER_BID: Final = 3  # cards written at once for one bid
DEBOUNCE_SECONDS: Final = 30.0  # a changed bid must be quiet this long before its stale cards are written again


HANDLER: Final = "fact_extractor.cards"  # the name of the stderr handler, so that asking for it twice adds it once


class _Stderr(logging.Handler):
    """Prints each record's message to whatever `sys.stderr` is when it is logged."""

    def emit(self, record: logging.LogRecord) -> None:
        sys.stderr.write(record.getMessage() + "\n")


def log_to_stderr() -> None:
    """Make the card log print to stderr (the server and the CLI call this once; a second call does nothing)."""
    if not any(h.get_name() == HANDLER for h in log.handlers):
        handler = _Stderr()
        handler.set_name(HANDLER)
        log.addHandler(handler)
    log.setLevel(logging.INFO)


# --- the runner ------------------------------------------------------------------------------------------------


@dataclass
class _Run:
    bid: Bid
    card_id: str
    reason: str
    state: str = QUEUED
    run_id: str = field(default_factory=lambda: f"run_{secrets.token_hex(4)}")
    warm: bool = False  # its first model call returned: the prompt prefix is cached
    events: list[Rec] = field(default_factory=list)
    task: asyncio.Task[None] | None = None
    conflict: tuple[str, str] = ("", "")  # reason `conflict_answered`: the conflict's ID and title


@dataclass
class _BidState:
    bid: Bid
    runs: dict[str, _Run] = field(default_factory=dict)  # queued and running, in the order queued
    watchers: list[asyncio.Queue[Rec]] = field(default_factory=list)
    timer: asyncio.TimerHandle | None = None
    judging: asyncio.Task[None] | None = None  # the request about new facts, while one is out


@dataclass(frozen=True)
class _Job:
    """One run as it started: what its result is made from."""

    run: _Run
    started: str
    facts: dict[str, Rec]
    docs: list[str]

    def result(self, card: CardDef, turn: HeadlessResult) -> CardResult:
        """The result of a finished turn: its answer with the facts it cites, the figures no fact states, and the hash it is stale by."""
        if turn.error:
            return replace(self.failure(turn.error), cost=turn.cost, steps=turn.steps, planning=turn.planning)
        cites = card_cites(turn.text, self.facts, self.run.bid.paths)
        inputs = inputs_for(cites.cited, self.facts, documents=self.docs, prompt=card.prompt)
        return CardResult(self.run.run_id, self.run.reason, turn.text, cites.cited, inputs, inputs.digest(), cites.unchecked, turn.steps,
                          turn.planning, self.started, stamp(), "", turn.cost, log_file(card.id), *self.run.conflict)

    def failure(self, error: str) -> CardResult:
        """A failed run keeps the card's earlier answer, with the error; a card with none gets an empty result that says why."""
        bid, card_id, error = self.run.bid, self.run.card_id, error or "the run failed"
        earlier = read_all(bid).get(card_id)
        if earlier is not None:
            return replace(earlier, error=error, finished_at=stamp(), log=log_file(card_id))
        empty = inputs_for((), {}, documents=(), prompt="")
        return CardResult(self.run.run_id, self.run.reason, "", (), empty, "", started_at=self.started, finished_at=stamp(), error=error,
                          log=log_file(card_id), conflict_id=self.run.conflict[0], conflict_title=self.run.conflict[1])


class CardRunner:
    """Writes cards. `ledger_of` gives a bid's ledger and `agent_of` the turn's services over it (the model, the checker, the settings)."""

    def __init__(self, ledger_of: Callable[[Bid], Ledger], agent_of: Callable[[Ledger], Agent], *,
                 slots: int = DEFAULT_CARD_SLOTS, per_bid: int = PER_BID, debounce: float = DEBOUNCE_SECONDS,
                 decisions: DecisionsClient | None = None) -> None:
        self.ledger_of, self.agent_of, self.decisions = ledger_of, agent_of, decisions
        self.slots, self.per_bid, self.debounce = slots, per_bid, debounce
        self._bids: dict[str, _BidState] = {}

    # --- state -----------------------------------------------------------------------------------------------

    def _state(self, bid: Bid) -> _BidState:
        return self._bids.setdefault(str(bid.folder.resolve()), _BidState(bid))

    def _peek(self, bid: Bid) -> _BidState | None:
        return self._bids.get(str(bid.folder.resolve()))

    def status(self, bid: Bid, card_id: str) -> tuple[str, str] | None:
        """(`queued` or `running`, the reason) of a card that is waiting or being written; None when it is neither."""
        st = self._peek(bid)
        run = st.runs.get(card_id) if st else None
        return (run.state, run.reason) if run else None

    def buffered(self, bid: Bid) -> list[Rec]:
        """What a page that joins now needs, in order: each waiting or running card's state, and the events of each running one so far."""
        st = self._peek(bid)
        out: list[Rec] = []
        for run in st.runs.values() if st else ():
            out.append(self._state_event(run))
            out += run.events
        return out

    def busy(self, bid: Bid) -> bool:
        st = self._peek(bid)
        return bool(st and st.runs)

    def stale_cards(self, bid: Bid) -> dict[str, Freshness]:
        """The cards with a written answer that is stale now (not those queued or running, nor failed ones), with why."""
        ledger = self.ledger_of(bid)
        facts, docs, results = facts_by_id(ledger), document_marks(bid), read_all(bid)
        found = {c.id: freshness(c, results.get(c.id), facts=facts, documents=docs) for c in cards_of(bid) if c.runs}
        return {i: f for i, f in found.items() if f.state == STALE and self.status(bid, i) is None}

    def missing_or_stale(self, bid: Bid) -> dict[str, str]:
        """The cards a read should write: those with no answer, a failed one, or a stale one, with the reason each is written for."""
        ledger = self.ledger_of(bid)
        facts, docs, results = facts_by_id(ledger), document_marks(bid), read_all(bid)
        todo: dict[str, str] = {}
        for c in cards_of(bid):
            if not c.runs or self.status(bid, c.id) is not None:
                continue
            if freshness(c, results.get(c.id), facts=facts, documents=docs).state != DONE:
                todo[c.id] = "after_read"
        return todo

    # --- queueing --------------------------------------------------------------------------------------------

    def queue(self, bid: Bid, card_ids: Iterable[str], reason: str, *, conflict: tuple[str, str] = ("", "")) -> list[str]:
        """Queue the cards to be written, for `reason` (one of `card_results.REASONS`; `conflict_answered` names the conflict, its ID and
        title, in `conflict`). A card already queued or running stays as it is.
        Refuses, writing nothing, an ID the bid has no card for and the outline card (a mirror: drawn by code). Returns the IDs queued."""
        ids = list(dict.fromkeys(card_ids))
        cards = {c.id: c for c in cards_of(bid)}
        for i in ids:
            if i not in cards:
                raise BadRequest(f"the bid has no card {i!r}; its cards are {', '.join(cards)}")
            if not cards[i].runs:
                raise BadRequest(f"card {i!r} is drawn from the bid's latest outline and is never written; nothing to run")
        st = self._state(bid)
        added = [i for i in ids if i not in st.runs]
        for i in added:
            st.runs[i] = _Run(bid, i, reason, conflict=conflict)
            self._announce(st, st.runs[i])
        self._pump()
        return added

    def queue_after_conflict(self, bid: Bid, conflict_id: str) -> list[str]:
        """A conflict's answer, the changes its run wrote or its take back changed the bid: queue at once (no debounce) the cards whose
        answer went stale, for the reason `conflict_answered`, with the conflict named on each. A card already queued or running is left
        as it is; the debounced pass of `notify_change` does not queue a card twice. Returns the IDs queued."""
        stale = self.stale_cards(bid)
        if not stale:
            return []
        found = self.ledger_of(bid).state().conflict(conflict_id)
        return self.queue(bid, stale, "conflict_answered", conflict=(conflict_id, text(found, "title") if found else ""))

    def rewriting(self, bid: Bid, conflict_id: str) -> list[str]:
        """The cards queued or running now for the conflict's answer."""
        st = self._peek(bid)
        return [i for i, r in st.runs.items() if r.conflict[0] == conflict_id] if st else []

    def queue_after_read(self, bid: Bid) -> list[str]:
        """After a bid is read: queue every card with no answer, a failed one or a stale one. Called on the event loop."""
        todo = self.missing_or_stale(bid)
        return self.queue(bid, todo, "after_read") if todo else []

    def _pump(self) -> None:
        """Start queued cards while the limits allow: the first of a batch alone, the rest once its first call has returned."""
        for st in list(self._bids.values()):
            while self._can_start(st) and self._start_next(st):
                pass

    def _can_start(self, st: _BidState) -> bool:
        running = [r for r in st.runs.values() if r.state == RUNNING]
        waiting = [r for r in st.runs.values() if r.state == QUEUED]
        total = sum(1 for s in self._bids.values() for r in s.runs.values() if r.state == RUNNING)
        return bool(waiting) and len(running) < self.per_bid and total < self.slots and all(r.warm for r in running)

    def _start_next(self, st: _BidState) -> bool:
        run = next((r for r in st.runs.values() if r.state == QUEUED), None)
        if run is None:
            return False
        run.state = RUNNING
        run.task = asyncio.get_running_loop().create_task(self._work(st, run))
        self._announce(st, run)
        return True

    # --- one run ---------------------------------------------------------------------------------------------

    async def _work(self, st: _BidState, run: _Run) -> None:
        state = FAILED
        try:
            state = await self._write(st, run)
        except asyncio.CancelledError:
            state = "cancelled"
            raise
        finally:
            run.warm = True
            st.runs.pop(run.card_id, None)
            self._tell(st, {"type": "card", "card_id": run.card_id, "state": state, "reason": run.reason})
            log.info("card bid=%s card=%s reason=%s state=%s", st.bid.bid_id, run.card_id, run.reason, state)
            if state != "cancelled":
                self._batch_over(st)
                self._pump()

    def _batch_over(self, st: _BidState) -> None:
        """A batch ended (nothing is queued or running for the bid): settle a new bid's Overview. `settle` acts once, when every system
        card has a result, and never on a bid the reader arranged; a failure is logged and never stops the next card."""
        if st.runs:
            return
        try:
            settle(st.bid)
        except Exception:
            log.exception("card bid=%s: settling the Overview failed", st.bid.bid_id)

    async def _write(self, st: _BidState, run: _Run) -> str:
        """Write the card and save the result; the state it ends in (done, or failed with the error kept on the card)."""
        bid = run.bid
        ledger = self.ledger_of(bid)
        job = _Job(run, stamp(), facts_by_id(ledger), document_marks(bid))  # what the answer is written from: the bid as the run starts
        try:
            card = next(c for c in cards_of(bid) if c.id == run.card_id)
            agent = self.agent_of(ledger)
            spec = HeadlessSpec(system_prompt(skills=False), card.prompt, RunLog(bid.folder / log_file(card.id), run.run_id),
                                context=[CARD_TURN, *bid_contents(agent)], progress=lambda e: self._progress(st, run, e))
            saved = job.result(card, await HeadlessTurn(agent, spec).run())
        except asyncio.CancelledError:
            raise
        except Exception as e:  # the card shows the error; the run never takes the server down
            log.exception("card bid=%s card=%s: the run failed", bid.bid_id, run.card_id)
            saved = job.failure(f"{type(e).__name__}: {e}")
        save_result(bid, run.card_id, saved)
        return FAILED if saved.error else DONE

    # --- events ----------------------------------------------------------------------------------------------

    @staticmethod
    def _state_event(run: _Run) -> Rec:
        return {"type": "card", "card_id": run.card_id, "state": run.state, "reason": run.reason}

    def _announce(self, st: _BidState, run: _Run) -> None:
        self._tell(st, self._state_event(run))
        log.info("card bid=%s card=%s reason=%s state=%s", st.bid.bid_id, run.card_id, run.reason, run.state)

    def _progress(self, st: _BidState, run: _Run, event: Rec) -> None:
        """A stream event of a running card: kept for a page that joins late, and sent to the pages watching. Its arrival means the first
        model call has returned, so the next card of the batch may start."""
        wrapped: Rec = {"type": "event", "card_id": run.card_id, "run_id": run.run_id, "event": event}
        run.events.append(wrapped)
        self._tell(st, wrapped)
        if not run.warm:
            run.warm = True
            self._pump()

    def _tell(self, st: _BidState, event: Rec) -> None:
        for q in st.watchers:
            q.put_nowait(event)

    async def watch(self, bid: Bid, *, keep_alive: float = 15.0) -> AsyncIterator[Rec | None]:
        """What a page watching the bid's cards is sent: first what it missed (`buffered`), then every state change and event as it
        happens; `None` every `keep_alive` seconds while nothing does. Ends once no card is queued or running."""
        st = self._state(bid)
        q: asyncio.Queue[Rec] = asyncio.Queue()
        st.watchers.append(q)
        try:
            for event in self.buffered(bid):
                yield event
            while not q.empty() or st.runs:
                try:
                    yield await asyncio.wait_for(q.get(), keep_alive)
                except TimeoutError:
                    yield None
        finally:
            st.watchers.remove(q)

    # --- changes and ends ------------------------------------------------------------------------------------

    def notify_change(self, bid: Bid) -> None:
        """The bid's facts or conflicts changed: once it has been quiet for `debounce` seconds, write again every card that went stale.
        A change before then starts the wait again. Does nothing when no event loop runs."""
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        st = self._state(bid)
        if st.timer is not None:
            st.timer.cancel()
        st.timer = loop.call_later(self.debounce, self._quiet, st)

    def _quiet(self, st: _BidState) -> None:
        st.timer = None
        try:
            stale = self.stale_cards(st.bid)
        except Exception:  # the bid was deleted meanwhile, or its files cannot be read
            log.exception("card bid=%s: checking for stale cards failed", st.bid.bid_id)
            return
        for reason in dict.fromkeys(f.reason for f in stale.values()):
            self.queue(st.bid, [i for i, f in stale.items() if f.reason == reason], reason)
        self._new_facts(st)

    def _new_facts(self, st: _BidState) -> None:
        """Ask which written cards the team's new facts belong in; one request at a time for a bid."""
        client = self.decisions
        if client is None or (st.judging is not None and not st.judging.done()):
            return
        try:
            todo = self.unseen_facts(st.bid)
        except Exception:  # the bid was deleted meanwhile, or its files cannot be read
            log.exception("card bid=%s: checking for new facts failed", st.bid.bid_id)
            return
        if todo:
            st.judging = asyncio.get_running_loop().create_task(self._judge(st, client, todo))

    def unseen_facts(self, bid: Bid) -> dict[str, list[str]]:
        """Card ID -> the facts the team added that its answer has not seen and no request has answered for it. Only cards that are
        written and fresh and neither queued nor running: a stale card is being written again and will see the new facts."""
        ledger = self.ledger_of(bid)
        added = card_new_facts.added_facts(ledger)
        if not added:
            return {}
        facts, docs, results, seen = facts_by_id(ledger), document_marks(bid), read_all(bid), card_new_facts.judged(bid)
        out: dict[str, list[str]] = {}
        for c in cards_of(bid):
            result = results.get(c.id)
            if not c.runs or result is None or self.status(bid, c.id) is not None:
                continue
            if freshness(c, result, facts=facts, documents=docs).state == DONE and (ids := card_new_facts.waiting(c, result, added, judged=seen.get(c.id, set()))):
                out[c.id] = ids
        return out

    async def _judge(self, st: _BidState, client: DecisionsClient, todo: dict[str, list[str]]) -> None:
        """One request for each set of unseen facts (usually one): the cards it names are queued for `facts_added`. Never raises."""
        try:
            facts = facts_by_id(self.ledger_of(st.bid))
            cards = {c.id: c for c in cards_of(st.bid)}
            for ids, card_ids in card_new_facts.groups(todo):
                await self._judge_group(st, client, facts=[facts[i] for i in ids if i in facts], cards=[cards[i] for i in card_ids])
        except Exception:
            log.exception("card bid=%s: asking about new facts failed", st.bid.bid_id)

    async def _judge_group(self, st: _BidState, client: DecisionsClient, *, facts: list[Rec], cards: list[CardDef]) -> None:
        bid, ids = st.bid, [text(f, "fact_id") for f in facts]
        try:
            asked = await card_new_facts.ask(client, facts, cards)
        except Exception as e:  # nothing is answered: the next change asks again
            log.exception("card bid=%s: asking about new facts failed", bid.bid_id)
            card_new_facts.keep(bid, facts=ids, asked=None, queued=[], error=f"{type(e).__name__}: {e}"[:300])
            return
        queued = card_new_facts.rewrite(asked)
        card_new_facts.keep(bid, facts=ids, asked=asked, queued=queued)
        if queued:
            self.queue(bid, queued, "facts_added")

    async def stop_card(self, bid: Bid, card_id: str) -> None:
        """The card is going: drop it from the queue, or stop it when it is running and wait until it has (nothing more is saved for it)."""
        st = self._peek(bid)
        run = st.runs.pop(card_id, None) if st else None
        if st is None or run is None:
            return
        await self._end(st, [run])
        self._pump()

    async def stop(self, bid: Bid) -> None:
        """The bid is going: drop its waiting cards and stop the running ones, and wait until they have (nothing more is saved for them,
        and nothing is written into the bid's folder after this returns)."""
        st = self._bids.pop(str(bid.folder.resolve()), None)
        if st is None:
            return
        if st.timer is not None:
            st.timer.cancel()
        if st.judging is not None:
            st.judging.cancel()
            await asyncio.gather(st.judging, return_exceptions=True)
        runs = list(st.runs.values())
        st.runs.clear()
        await self._end(st, runs)

    async def _end(self, st: _BidState, runs: list[_Run]) -> None:
        """Stop these runs: a running one says so itself when its task ends (`_work`); one still queued is told of here."""
        for run in runs:
            if run.task is None:
                self._tell(st, {"type": "card", "card_id": run.card_id, "state": "cancelled", "reason": run.reason})
                log.info("card bid=%s card=%s reason=%s state=cancelled", st.bid.bid_id, run.card_id, run.reason)
        tasks = [r.task for r in runs if r.task is not None]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    def watchers(self, bid: Bid) -> int:
        """How many pages are watching the bid's cards (`watch`)."""
        st = self._peek(bid)
        return len(st.watchers) if st else 0

    async def wait_idle(self) -> None:
        """Return when no card is queued or running (a debounce still waiting is not waited for)."""
        while True:
            tasks = [r.task for s in self._bids.values() for r in s.runs.values() if r.task is not None]
            if not tasks and not any(s.runs for s in self._bids.values()):
                return
            await asyncio.gather(*tasks, return_exceptions=True)
            await asyncio.sleep(0)
