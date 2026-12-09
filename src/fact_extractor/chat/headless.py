"""A turn with no person in it: the chat's own machine (`turn.Turn`) run for a caller that sets everything and reads the result.

The Overview's cards (docs/plan-f-items.md, F6-F8) and the conflict cards' agent (F10) are written by a turn. What differs from
the chat:

- the caller sets the system prompt, the message (the card's prompt) and the `Ctx` (so F10 can give it a write tag and a `guard`);
- the caller picks the tools offered: the checked reads and outputs for a card (`CARD_TOOLS`), write tools for F10. Any other call
  is refused, naming the tools that work (`guards.check_offered`); `ask_customer` is never offered;
- there is no history: the conversation is a file of the caller's own (`RunLog`), never the bid's chat session;
- planning, when on, never waits for approval (`Planning(ask="never")`); a question, from the planner or a text plan, nobody can
  answer ends the turn as failed with the question as its error;
- `compose` off keeps the model's own last reply (the compose call writes the reply again, with the chat's instruction, so a closing line
  that code reads would not survive it);
- the round limit, the model (`Agent.model`, so tests script it) and a callback for every stream event are parameters.

`HeadlessTurn.run()` plays the turn and gives a `HeadlessResult`. Cancelling the task that runs it ends the log with "cancelled"
and re-raises. No FastAPI import here.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable, Collection, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path

from ..domain.records import Rec, text
from ..ledger import entries
from ..settings import Settings
from ..store import append_jsonl
from .agent import Agent
from .calls import system_msg, user_msg
from .contents import contents_text, maps_of, places_of, purposes_of
from .ctx import Ctx
from .history import cache_key
from .log import TurnLog
from .plan import Feedback, Planning, shown_plan
from .search import documents_of
from .sessions import Conversation
from .state import TurnState
from .tools import BY_NAME, checked_offer
from .turn import Stage, Turn, message

CARD_TOOLS = ("search", "get_fact", "get_values", "about", "list_conflicts", "get_matrix", "get_outline", "get_overview", "get_bid",
              "table", "chart", "calendar", "summarise")  # what a card is written with: reads, and the checked output tools
ROUNDS = 8  # rounds of tools a headless turn may use, unless the caller says


class RunLog:
    """The conversation of a headless turn, in a file of its own (a card's `cards/<card>.jsonl`): it keeps no history, so the
    turn starts from the caller's messages alone, and what it writes (the message, the turn log) is for review."""

    def __init__(self, path: Path, run_id: str) -> None:
        self.path = path
        self.run_id = run_id

    def session(self) -> str:
        return self.run_id

    def messages(self) -> list[Rec]:
        return []

    def append_message(self, message: Rec) -> None:
        append_jsonl(self.path, {"event": "message", "message": message})

    def append_events(self, sid: str, events: list[Rec]) -> None:
        for e in events:
            append_jsonl(self.path, e)


class _NoJudge:
    """Planning needs a judge for the reply to a plan that waits; a headless turn has no such reply."""

    async def judge(self, context: str, plan: str, reply: str) -> Feedback:
        raise RuntimeError("a headless turn has no reply to judge")


@dataclass
class HeadlessSpec:
    """What a headless turn is given."""

    system: str  # the first system message: the chat's `prompt.system_prompt()` keeps the cached prefix of the chat
    message: str  # what the turn is asked: the card's prompt
    conversation: Conversation  # where its log goes (`RunLog`)
    offered: Collection[str] = CARD_TOOLS
    context: Sequence[str] = ()  # more system messages before the message, e.g. `prompt.CARD_TURN` and `bid_contents(ledger)`
    ctx: Ctx | None = None  # None: a plain one; F10 passes its own, with the write tag and `guard` set
    rounds: int = ROUNDS
    plan: bool = True  # look up and plan first (never waiting for approval); False: the plain tool loop
    compose: bool = True  # False: the model's own last reply is kept, with no compose call to rewrite it (F10: its last line is read by code)
    progress: Callable[[Rec], None] | None = None  # called with every stream event (text, tool, progress, plan, changed, error, done)


@dataclass(frozen=True)
class HeadlessResult:
    text: str  # the reply as it was stored: block lines cleaned; empty when the turn failed
    steps: tuple[Rec, ...]  # the tool runs
    written: tuple[Rec, ...]  # the correction-log entries written during the turn
    cost: float  # estimated dollars
    error: str  # why it failed; "" when it did not
    planning: str = ""  # the plan as it was shown, or ""
    totals: Rec = field(default_factory=dict)  # the turn log's totals: calls, tokens, seconds, cost

    @property
    def ok(self) -> bool:
        return not self.error


def bid_contents(agent: Agent) -> list[str]:
    """The bid's contents page as a system message the chat also sends (so a card's search can read a section by its title);
    none when the bid has no read documents."""
    maps = maps_of(agent.ledger)
    page = contents_text(maps, documents_of(agent.ledger), purposes_of(agent.ledger, maps))
    return [page] if page else []


class HeadlessTurn(Turn):
    """One headless turn: `await HeadlessTurn(agent, spec).run()`. `agent` supplies the ledger, model holder, model and settings."""

    def __init__(self, agent: Agent, spec: HeadlessSpec) -> None:
        offered = checked_offer(spec.offered)
        planning = Planning(_NoJudge(), "never") if spec.plan else None
        own = replace(agent, conversation=spec.conversation, offered=offered, rounds=spec.rounds, planning=planning, cards=None)
        super().__init__(own, spec.message)
        self.spec = spec

    def begin(self) -> TurnState:
        a, spec = self.agent, self.spec
        store = a.store
        tlog = TurnLog(store, store.session())
        ids: Rec = {"session_id": tlog.session_id, "turn_id": tlog.turn_id}
        store.append_message({**message("user", spec.message), **ids})
        tlog.log("user_message", text=spec.message)
        ctx = spec.ctx or Ctx(a.ledger, a.holder)
        ctx.tlog, ctx.said, ctx.log_start, ctx.checker, ctx.vectors = tlog, spec.message, len(a.ledger.log()), a.checker, a.vectors
        ctx.reading = a.reading
        ctx.offered = frozenset({*(a.offered or ()), "propose_plan", "update_plan"}) if spec.plan else a.offered
        ctx.places = places_of(maps_of(a.ledger))
        messages = [system_msg(spec.system), *[system_msg(c) for c in spec.context], user_msg(spec.message)]
        effort = (a.settings or Settings.load()).compose_effort if spec.compose else None
        return TurnState(a, store, tlog, ctx, spec.message, [], "", cache_key(a.ledger.bid.folder), ids, messages, effort)

    def _tell(self, said: str) -> Rec:
        """The plan is progress, not part of the card: it is shown to a watcher and never kept in the answer."""
        return {"type": "progress", "name": "plan", "text": said.strip()}

    async def _explore(self) -> AsyncIterator[Rec]:
        """As the chat's; but a plan that lists changes when no tool that changes anything is offered lists none, or the answer would end
        with a note that they were not made."""
        async for event in super()._explore():
            yield event
        route = self.s.route
        if route is not None and route.changes and not any(BY_NAME[n].changes for n in self.agent.offered or ()):
            route.changes, self.s.ctx.plan_changes = [], set()

    async def _ask(self) -> AsyncIterator[Rec]:
        """Nobody can answer: the turn fails, and the question is the error."""
        s = self.s
        question = text(s.ctx.asked, "question") if s.ctx.asked is not None else (s.route.question if s.route else "")
        s.error = question or "the planner asked for approval, which a headless turn never waits for"
        s.tlog.log("asked_in_headless", question=s.error)
        self.goto(Stage.FINISH)
        none: list[Rec] = []  # a stage is a generator of events; this one has none
        for event in none:
            yield event

    async def run(self) -> HeadlessResult:
        done: Rec = {}
        try:
            async for event in self.events():
                if self.spec.progress is not None:
                    self.spec.progress(event)
                if event.get("type") == "done":
                    done = event
        except asyncio.CancelledError:
            if hasattr(self, "s"):
                self.s.tlog.end("cancelled")
            raise
        return self._result(done)

    def _result(self, done: Rec) -> HeadlessResult:
        s = self.s
        reply = done.get("message")
        stored = text(reply, "text") if isinstance(reply, dict) else ""
        cost = s.tlog.totals.get("cost_usd", 0.0)
        steps = tuple(s.steps)
        return HeadlessResult("" if s.error else stored, steps, tuple(s.ctx.ledger.log()[s.ctx.log_start:]), cost, s.error or "",
                              shown_plan(s.route) if s.route is not None and s.route.steps else "", dict(s.tlog.totals))
