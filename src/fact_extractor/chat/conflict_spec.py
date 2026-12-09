"""The headless turn that applies a customer's answer to a conflict (F10, DECISIONS 9.52): the tools it is offered, the tag on what it
writes, the check that stops it once the answer is taken back, and the spec that holds them. The runner (one run at a time per bid)
builds the spec with `conflict_spec` and plays it with `HeadlessTurn`."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from ..domain.records import Rec
from .agent import Agent
from .conflict_message import message
from .ctx import Ctx
from .errors import ToolError
from .headless import HeadlessSpec, RunLog, bid_contents
from .prompt import CONFLICT_DECISION
from .tools import BY_NAME

CONFLICT_TOOLS = ("search", "get_fact", "get_values", "about", "list_conflicts", "edit_fact", "add_fact", "delete_fact", "set_value")
CONFLICT_ROUNDS = 10  # rounds of tools: several facts may state the changed thing
TAKEN_BACK = "the customer took this answer back, so nothing may be written. Stop; your last line is NOT APPLIED: the answer was taken back."


def taken_back_guard(live: Callable[[], bool]) -> Callable[[str, Rec], None]:
    """A `Ctx.guard` that refuses every tool that changes something once `live()` says the answer is no longer in force."""

    def guard(name: str, args: Rec) -> None:
        tool = BY_NAME.get(name)
        if tool is not None and tool.changes and not live():
            raise ToolError(TAKEN_BACK)

    return guard


@dataclass(frozen=True)
class Answer:
    """The customer's answer a run applies, and the run's own ID."""

    picks: Sequence[int]  # the options picked (none: own words alone)
    own_words: str | None
    choice: str  # the ID of the `resolve` entry the answer made
    run_id: str


def conflict_spec(agent: Agent, conflict: Rec, sources: Sequence[Rec], *, answer: Answer, log_path: Path, live: Callable[[], bool],
                  progress: Callable[[Rec], None] | None = None) -> HeadlessSpec:
    """The spec of one run. Everything the run writes goes through a view of the ledger tagged with the answer's `choice` (its `resolve`
    entry) and the run's ID; `live` says whether the answer still stands, and a write is refused once it does not. No plan, no approval."""
    ctx = Ctx(agent.ledger.tagging(answer.choice, answer.run_id), agent.holder, guard=taken_back_guard(live))
    text = message(conflict, sources, picks=answer.picks, own_words=answer.own_words)
    return HeadlessSpec(CONFLICT_DECISION, text, RunLog(log_path, answer.run_id), offered=CONFLICT_TOOLS, context=bid_contents(agent),
                        ctx=ctx, rounds=CONFLICT_ROUNDS, plan=False, compose=False, progress=progress)
