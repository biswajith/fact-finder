"""The conflict-decision runner (F10, DECISIONS 9.54): applies a customer's answer to a conflict with one headless chat turn.

`wants_run` says whether an answer needs a run: own words do, and so does a pick that carries its own changes (the code applied
those already; the run brings other facts that state the losing value into line). "Ask the buyer" stands alone and starts none, and
neither does a pick that changes nothing ("Keep..."). `ConflictRunner.start` queues the run: one at a time for each bid, the next
starts when the one before it ends. A run is `conflict_spec.conflict_spec` played by a `HeadlessTurn`; everything it writes goes
through a view of the ledger tagged with the answer's `choice` and the run's ID, and is refused once the answer is no longer in
force (taken back by `reopen`, here or in the chat). Its record (`conflict_runs.RunRecord`) is saved on every event. A run that ends having written tells `on_written` (the cards that went stale are queued at once). `cancel` ends a
queued or running run of a conflict: its record ends `cancelled`. Everything is called on one event loop. No FastAPI import here."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from ..bid.manifest import Bid, stamp
from ..domain.ledger import live_entries
from ..domain.records import Rec, flag, recs, text
from ..ledger import Ledger
from ..ledger.contradict import REASON as CONTRADICTS, contradicts_pick
from ..ledger.voices import sources
from . import conflict_runs as cr
from .agent import Agent
from .conflict_message import closing, malformed
from .conflict_spec import Answer, conflict_spec
from .headless import HeadlessResult, HeadlessTurn

log = logging.getLogger("fact_extractor.conflicts")


def carries_changes(option: Rec) -> bool:
    """Whether choosing the option changes something by itself: it has changes of its own, or it names the citation that wins (a
    contradiction inside one document). "Ask the buyer" and "Keep..." carry none."""
    return not flag(option, "question") and bool(recs(option, "changes") or option.get("citation"))


def wants_run(conflict: Rec, picks: Sequence[int], own_words: str | None) -> bool:
    """Whether an answer needs the agent: it picked no "Ask the buyer" (that stands alone), and it has own words or a pick that
    carries its own changes."""
    if conflict.get("origin") == "policy":
        return False  # a company-rule answer changes no fact: nothing for the agent to do, whatever the words
    options = recs(conflict, "options")
    chosen = [options[i] for i in picks if 0 <= i < len(options)]
    if any(flag(o, "question") for o in chosen):
        return False
    return bool((own_words or "").strip()) or any(carries_changes(o) for o in chosen)


def choice_of(ledger: Ledger, run_id: str) -> str:
    """The ID of the `resolve` entry that started the run (it names the run)."""
    return next((text(e, "id") for e in ledger.log() if e.get("op") == "resolve" and text(e, "run") == run_id), "")


def in_force(ledger: Ledger, choice: str) -> bool:
    """Whether the answer (its `resolve` entry) still stands: it was not taken back."""
    return any(text(e, "id") == choice for e in live_entries(ledger.log()))


def live_choices(ledger: Ledger) -> set[str]:
    """The IDs of the `resolve` entries still in force."""
    return {text(e, "id") for e in live_entries(ledger.log()) if e.get("op") == "resolve"}


@dataclass
class _Job:
    bid: Bid
    answer: Answer
    record: cr.RunRecord
    task: asyncio.Task[None] | None = None


@dataclass
class _BidState:
    jobs: list[_Job] = field(default_factory=list)  # the first one runs (once it has a task); the others wait


class ConflictRunner:
    """Runs the agent for an answer. `ledger_of` gives a bid's ledger and `agent_of` the turn's services over it."""

    def __init__(self, ledger_of: Callable[[Bid], Ledger], agent_of: Callable[[Ledger], Agent], *,
                 on_written: Callable[[Bid, str], object] | None = None) -> None:
        self.ledger_of, self.agent_of = ledger_of, agent_of
        self.on_written = on_written  # told (bid, conflict ID) when a run ends having written: the Overview's cards are written again
        self._bids: dict[str, _BidState] = {}

    def _state(self, bid: Bid) -> _BidState:
        return self._bids.setdefault(str(bid.folder.resolve()), _BidState())

    def _peek(self, bid: Bid) -> _BidState | None:
        return self._bids.get(str(bid.folder.resolve()))

    def busy(self, bid: Bid) -> bool:
        st = self._peek(bid)
        return bool(st and st.jobs)

    # --- queueing --------------------------------------------------------------------------------------------

    def start(self, bid: Bid, conflict_id: str, answer: Answer) -> str:
        """Queue the run of an answer (the run's ID is `answer.run_id`; the record is saved at once, `queued`) and start it when no
        other run of the bid is going. Returns the run's ID."""
        record = cr.RunRecord(answer.run_id, conflict_id, answer.choice, queued_at=stamp())
        conflict = self.ledger_of(bid).state().conflict(conflict_id)
        if conflict is not None and contradicts_pick(conflict, answer.picks, answer.own_words):  # no model call: the words decide it
            record.status, record.reason, record.started_at, record.finished_at = cr.NOT_APPLIED, CONTRADICTS, stamp(), stamp()
            cr.save(bid, record)
            log.info("conflict-run bid=%s conflict=%s run=%s state=not_applied (%s)", bid.bid_id, conflict_id, answer.run_id, CONTRADICTS)
            return answer.run_id
        cr.save(bid, record)
        st = self._state(bid)
        st.jobs.append(_Job(bid, answer, record))
        log.info("conflict-run bid=%s conflict=%s run=%s state=queued", bid.bid_id, conflict_id, answer.run_id)
        self._pump(st)
        return answer.run_id

    def _pump(self, st: _BidState) -> None:
        if st.jobs and st.jobs[0].task is None:
            job = st.jobs[0]
            job.task = asyncio.get_running_loop().create_task(self._work(st, job))

    # --- one run ---------------------------------------------------------------------------------------------

    async def _work(self, st: _BidState, job: _Job) -> None:
        try:
            await self._play(job)
        except asyncio.CancelledError:
            self._end(job, cr.CANCELLED)
            raise
        except Exception as e:  # the record shows the error; a run never takes the server down
            log.exception("conflict-run bid=%s run=%s: failed", job.bid.bid_id, job.record.run_id)
            self._end(job, cr.FAILED, error=f"{type(e).__name__}: {e}")
        finally:
            if job in st.jobs:
                st.jobs.remove(job)
            self._pump(st)

    async def _play(self, job: _Job) -> None:
        bid, answer, rec = job.bid, job.answer, job.record
        ledger = self.ledger_of(bid)
        if not in_force(ledger, answer.choice):  # taken back while it waited
            self._end(job, cr.CANCELLED)
            return
        conflict = ledger.state().conflict(rec.conflict_id)
        if conflict is None:
            self._end(job, cr.FAILED, error=f"the conflict {rec.conflict_id} is no longer in the bid")
            return
        rec.status, rec.started_at = cr.RUNNING, stamp()
        cr.save(bid, rec)
        log.info("conflict-run bid=%s conflict=%s run=%s state=running", bid.bid_id, rec.conflict_id, rec.run_id)
        agent = self.agent_of(ledger)
        spec = conflict_spec(agent, conflict, sources(ledger.voices(conflict), ledger.state()), answer=answer,
                             log_path=bid.paths.conflict_run_log(rec.run_id), live=lambda: in_force(ledger, answer.choice),
                             progress=lambda e: self._progress(job, ledger, e))
        result = await HeadlessTurn(agent, spec).run()
        self._finish(job, ledger, result)
        if rec.entries:
            agent.holder.notify_change(ledger)
            if self.on_written is not None and in_force(ledger, answer.choice):
                self.on_written(bid, rec.conflict_id)

    def _progress(self, job: _Job, ledger: Ledger, event: Rec) -> None:
        """A tool step ran: keep its words and what the run has written so far."""
        if event.get("type") != "tool":
            return
        job.record.steps.append(text(event, "label") or text(event, "name"))
        job.record.entries = cr.written_by(ledger.log(), job.record.run_id)
        cr.save(job.bid, job.record)

    def _finish(self, job: _Job, ledger: Ledger, result: HeadlessResult) -> None:
        """The record's end, from the turn: failed with its error, cancelled when the answer was taken back, else what the last line says."""
        rec = job.record
        rec.entries, rec.cost = cr.written_by(ledger.log(), rec.run_id), result.cost
        if not in_force(ledger, rec.choice):
            self._end(job, cr.CANCELLED)
        elif result.error:
            self._end(job, cr.FAILED, error=result.error)
        else:
            applied, reason = closing(result.text)
            rec.closing = result.text.strip().splitlines()[-1].strip() if result.text.strip() else ""
            if applied:
                self._end(job, cr.APPLIED)
            elif malformed(reason):
                self._end(job, cr.FAILED, error=reason)
            else:
                self._end(job, cr.NOT_APPLIED, reason=reason)

    def _end(self, job: _Job, status: str, *, error: str = "", reason: str = "") -> None:
        """End the record in `status`, once: a record that already ended is left as it is."""
        rec = job.record
        if not rec.active:
            return
        rec.status, rec.error, rec.reason, rec.finished_at = status, error, reason, stamp()
        cr.save(job.bid, rec)
        log.info("conflict-run bid=%s conflict=%s run=%s state=%s", job.bid.bid_id, rec.conflict_id, rec.run_id, status)

    # --- ends ------------------------------------------------------------------------------------------------

    async def cancel(self, bid: Bid, conflict_id: str) -> list[str]:
        """The answer to the conflict was taken back: end its queued run and stop its running one (its record ends `cancelled`), and
        wait until it has. Returns the IDs of the runs ended. A write the run still tries is refused by its guard before then."""
        st = self._peek(bid)
        jobs = [j for j in st.jobs if j.record.conflict_id == conflict_id] if st else []
        if st is not None:
            await self._stop(st, jobs)
        return [j.record.run_id for j in jobs]

    async def stop(self, bid: Bid) -> None:
        """The bid is going: end every run of it and wait until they have (nothing more is written into its folder after this returns)."""
        st = self._bids.pop(str(bid.folder.resolve()), None)
        if st is not None:
            await self._stop(st, list(st.jobs))

    async def _stop(self, st: _BidState, jobs: list[_Job]) -> None:
        for job in jobs:
            if job.task is None:
                st.jobs.remove(job)
                self._end(job, cr.CANCELLED)
        tasks = [j.task for j in jobs if j.task is not None]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        for job in jobs:
            self._end(job, cr.CANCELLED)  # a task cancelled before its first step never ended its record
            if job in st.jobs:
                st.jobs.remove(job)
        self._pump(st)

    async def wait_idle(self) -> None:
        """Return when no run is queued or running."""
        while True:
            tasks = [j.task for s in self._bids.values() for j in s.jobs if j.task is not None]
            if not tasks and not any(s.jobs for s in self._bids.values()):
                return
            await asyncio.gather(*tasks, return_exceptions=True)
            await asyncio.sleep(0)
