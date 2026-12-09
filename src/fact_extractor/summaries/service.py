"""One summary service: reads, builds and rebuilds the sections of every bid.

A section's rows are written by the model from that section's facts and nothing else, and are stored with a fingerprint of
what they were written from. A changed, deleted or added fact, or a change by the bid team (a value set, a choice on a
conflict), makes the section stale; a stale section that has rows is rebuilt in the background, one at a time for each bid. A section with no rows is built when asked,
and every section is built as part of reading a bid (`build_missing`, run where the build finishes). A failed
call keeps the old rows and records the error. Every call goes through `llm/` and its `CallLog`, so a rebuild's cost is known.
No FastAPI import here.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from ..bid.manifest import Bid
from ..domain.records import Rec, recs, strs, sub, text
from ..domain.types import Json
from ..ledger import Ledger, State
from ..ledger import entries
from ..llm import CallLog, CompletionClient, ModelUnavailable, providers
from ..settings import Settings
from . import stored
from .check import shown_rows
from .fingerprint import Change, changes, input_hash
from .parse import parse_brief, parse_dates
from .prompt import summary_prompt, system_for, user_message
from .sections import BY_KEY, ON_READ, SECTIONS, Section, section_facts


@dataclass
class _BidQueue:
    queued: set[str] = field(default_factory=set)
    running: str | None = None
    task: asyncio.Task[None] | None = None


class SummaryService:
    """The summaries of every bid. One background task for each bid."""

    def __init__(self, model: CompletionClient | None = None, *, log: CallLog | None = None,
                 settings: Settings | None = None) -> None:
        self.log = log if log is not None else CallLog()
        self.model: CompletionClient = model or providers.completion(settings or Settings.load(), log=self.log)
        self._queues: dict[str, _BidQueue] = {}
        self.on_change: Callable[[Ledger], None] | None = None  # told when facts or conflicts change: the card runner (chat/card_runner.py)

    def _queue(self, bid: Bid) -> _BidQueue:
        return self._queues.setdefault(str(bid.paths.facts), _BidQueue())

    # --- reading ------------------------------------------------------------------------

    def _view(self, section: Section, state: State, *, saved: Rec, queue: _BidQueue) -> Rec:
        facts = section_facts(section, state.facts)
        has_rows = saved.get("rows") is not None
        made = changes(state, facts)
        rows = shown_rows(state.facts, recs(saved, "rows"), dated=section.key == "dates", changes=made) if has_rows else []
        cited = {i for r in rows for i in strs(r, "fact_ids")}
        stale = has_rows and text(saved, "input_hash") != input_hash(facts, made)
        error = saved.get("error")
        return {
            "key": section.key, "title": section.title, "codes": [*section.codes], "rows": [*rows],
            "source": "app" if has_rows else None, "generated_at": saved.get("generated_at") if has_rows else None,
            "stale": stale, "updating": section.key in queue.queued or queue.running == section.key,
            "fact_count": len(facts),
            "uncovered": [text(f, "fact_id") for f in facts if text(f, "fact_id") not in cited] if has_rows else [],
            "error": error if isinstance(error, str) else None,
        }

    def sections(self, ledger: Ledger, state: State | None = None) -> list[Rec]:
        state = state or ledger.state()
        saved = sub(stored.read(ledger.bid), "sections")
        queue = self._queue(ledger.bid)
        return [self._view(s, state, saved=sub(saved, s.key), queue=queue) for s in SECTIONS]

    def view(self, ledger: Ledger) -> Rec:
        secs = self.sections(ledger)
        return {"sections": [*secs], "updating": any(s["updating"] for s in secs)}

    def section(self, ledger: Ledger, key: str) -> Rec:
        return next(s for s in self.sections(ledger) if s["key"] == key)

    # --- scheduling (call from the event loop) -------------------------------------------

    def generate(self, ledger: Ledger, keys: Sequence[str] | None = None) -> list[str]:
        """Queue the named sections (all when None) for generation, forced; returns the keys queued."""
        wanted = [s.key for s in SECTIONS if keys is None or s.key in keys]
        self._queue(ledger.bid).queued |= set(wanted)
        self._ensure_task(ledger)
        return wanted

    def notify_change(self, ledger: Ledger) -> None:
        """Facts or conflicts changed: tell the card runner, and queue every stale section that has rows."""
        if self.on_change is not None:
            self.on_change(ledger)
        stale = {text(s, "key") for s in self.sections(ledger) if s["stale"]}
        if stale:
            self._queue(ledger.bid).queued |= stale
            self._ensure_task(ledger)

    def _ensure_task(self, ledger: Ledger) -> None:
        queue = self._queue(ledger.bid)
        if queue.task is None or queue.task.done():
            queue.task = asyncio.get_running_loop().create_task(self._work(ledger, queue))

    async def _work(self, ledger: Ledger, queue: _BidQueue) -> None:
        try:
            while queue.queued:
                key = next(s.key for s in SECTIONS if s.key in queue.queued)
                queue.queued.discard(key)
                queue.running = key
                try:
                    await self.build(ledger, key)
                finally:
                    queue.running = None
        finally:
            queue.running = None
            queue.task = None

    async def wait_idle(self) -> None:
        """Return when no bid has a rebuild queued or running."""
        while True:
            tasks = [q.task for q in self._queues.values() if q.task is not None and not q.task.done()]
            if not tasks:
                return
            await asyncio.gather(*tasks, return_exceptions=True)

    # --- building ------------------------------------------------------------------------

    async def build_missing(self, ledger: Ledger, keys: Sequence[str] = ON_READ) -> list[str]:
        """Build, one call each and together, the named sections that have no rows yet or are stale: what reading a bid
        does once its facts are built. Returns the keys built. A failure is kept on its section; it never raises."""
        views = {text(s, "key"): s for s in self.sections(ledger)}
        todo = [k for k in keys if k in BY_KEY and (not views[k]["rows"] or views[k]["stale"])]
        await asyncio.gather(*(self.build(ledger, k) for k in todo))
        return todo

    async def _answer(self, spec: Section, facts: Sequence[Rec], made: Sequence[Change]) -> list[Rec]:
        """The section's rows from one model call (none for a section with no facts)."""
        raw = await self.model.ask(system_for(spec), user_message(facts, made), f"SUMMARY {spec.key}") if facts else ""
        return parse_dates(raw, facts, made) if spec.key == "dates" else parse_brief(raw, facts, [n for n, _ in spec.rows], changes=made)

    def _cost(self, purpose: str, since: int) -> Rec | None:
        found = [e for e in self.log.entries[since:] if e.purpose == purpose]
        if not found:
            return None
        e = found[-1]
        out: Rec = {"input_tokens": e.usage.input_tokens, "cached_tokens": e.usage.cached_tokens,
                    "output_tokens": e.usage.output_tokens, "seconds": e.seconds, "cost_usd": e.cost_usd}
        return out

    async def build(self, ledger: Ledger, key: str) -> None:
        """Generate one section now. A failed call records `error` and keeps the old rows."""
        spec = BY_KEY[key]
        state = ledger.state()
        facts = section_facts(spec, state.facts)
        made = changes(state, facts)
        since = len(self.log.entries)
        try:
            rows = await self._answer(spec, facts, made)
            rows_json: list[Json] = [*rows]
            result: Rec = {"rows": rows_json, "generated_at": entries.now(), "input_hash": input_hash(facts, made),
                           "error": None, "cost": self._cost(f"SUMMARY {key}", since),
                           "prompt": summary_prompt(spec) if facts else ""}
        except Exception as e:  # a failed call must not kill the rebuild loop
            result = {"error": str(e) if isinstance(e, ModelUnavailable) else f"{type(e).__name__}: {e}"}
        stored.save_section(ledger.bid, key, result)
