"""Making a widget the way the chat answers (docs/widget-lookups-plan.md): break the reader's words down, look the facts up
with the chat's read tools, then propose the widget from what was found.

A filter guessed by a model that never saw the facts picked the wrong ones (words that over- and under-match, a flag
narrowed by words). Here the model picks facts it has read. What it proposes has two parts:

- what this bid's widget uses: `fact_ids`, checked to be facts a tool returned in this session, and `left_out`;
- what is kept as the widget, for any bid: `title`, `task` (the writer's prompt), `shape`, `columns` and `lookups`. None of
  them may hold this bid's names or figures, or the widget could never go in the library: a proposal that does is sent back
  with what to take out.

No FastAPI import here; the session log goes to a sink of the caller's, never into the bid's chat.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from pydantic import ValidationError

from ..domain import names as N
from ..domain.records import Rec, text
from ..llm import ChatMessage, ToolCall, ToolSpec
from ..text.templates import fill, load
from .agent import Agent
from .args import ProposeWidgetArgs
from .breakdown import break_down
from .calls import CallPlan, assistant_calls, stream_logged, system_msg, tool_msg, user_msg
from .ctx import Ctx
from .history import cache_key
from .log import TurnLog
from .schema import schema_of
from .state import TurnState
from .toolrun import run_logged
from .tools import BY_NAME, READ_TOOLS, spec_of

ROUNDS = 4  # rounds of lookups; one more round may only propose
EXPLORE = load("fact_extractor.chat", "prompts/widget-explore.md", slots=("rounds",))
LAST_ROUND = load("fact_extractor.chat", "prompts/widget-last-round.md")
MIN_NAME = 4  # shorter names ("IT") are too often ordinary words


PROPOSE_SPEC: ToolSpec = {"type": "function", "function": {
    "name": "propose_widget", "description": "The widget: the facts it uses on this bid, and what is kept for any bid.",
    "parameters": {**schema_of(ProposeWidgetArgs)}}}
SPECS: list[ToolSpec] = [*[spec_of(BY_NAME[n]) for n in READ_TOOLS], PROPOSE_SPEC]


class _Events:
    """The session log, kept in memory for the caller."""

    def __init__(self) -> None:
        self.entries: list[Rec] = []

    def append_events(self, sid: str, events: list[Rec]) -> None:
        self.entries.extend(events)


@dataclass
class Made:
    proposal: Rec | None  # the accepted propose_widget arguments, or None
    seen: set[str] = field(default_factory=set)  # every fact ID a tool returned
    problems: list[str] = field(default_factory=list)  # why a proposal was sent back
    totals: Rec = field(default_factory=dict)  # llm_calls, seconds, cost_usd…
    log: list[Rec] = field(default_factory=list)


def fact_ids_in(value: object) -> set[str]:
    """Every fact ID a tool result holds, under `fact_id` or `fact_ids`, at any depth."""
    if isinstance(value, dict):
        own = {value["fact_id"]} if isinstance(value.get("fact_id"), str) else set()
        listed = {i for i in value.get("fact_ids") or [] if isinstance(i, str)} if isinstance(value.get("fact_ids"), list) else set()
        return own | listed | {i for v in value.values() for i in fact_ids_in(v)}
    if isinstance(value, list):
        return {i for v in value for i in fact_ids_in(v)}
    return set()


def _word(w: str) -> str:
    return rf"(?<!\w){re.escape(w)}(?!\w)"


def proper_names(facts: Sequence[Rec]) -> list[str]:
    """The bid's own names: the spellings of the names its facts record that it always writes capitalised. "Durham" is
    one; "services" and "support" are ordinary words the bid also uses as the names of its modules, and are not."""
    body = "\n".join(text(f, "text") for f in facts)
    spellings = {s for n in N.names(facts) for s in n.spellings if len(s) >= MIN_NAME}
    return sorted(s for s in spellings if s != s.lower() and not re.search(_word(s.lower()), body))


def bid_specific(fields: Sequence[str], names: Sequence[str]) -> list[str]:
    """What in these generic fields belongs to one bid: a figure, or one of the bid's own names (`proper_names`)."""
    body = " ".join(fields)
    found = [f"the figure {m.group(0)!r}" for m in re.finditer(r"\d[\d,.:/%$-]*", body)]
    return found + [f"the name {n!r}" for n in names if re.search(_word(n), body)]  # as written: "asset management" is generic


def check(raw: Rec, *, seen: set[str], names: Sequence[str]) -> tuple[Rec | None, str]:
    """The proposal, or None and what to fix: facts no tool returned, a table without columns, anything of this bid in what
    is kept for any bid."""
    try:
        a = ProposeWidgetArgs.model_validate(raw)
    except ValidationError as e:
        return None, "bad arguments: " + "; ".join(f"{'.'.join(str(p) for p in x['loc'])}: {x['msg']}" for x in e.errors())
    unseen = [i for i in a.fact_ids if i not in seen]
    if unseen:
        return None, f"use only fact IDs a tool returned: {', '.join(unseen[:10])} were not"
    if not a.fact_ids:
        return None, "give the facts the widget uses"
    if a.shape == "table" and not 2 <= len(a.columns) <= 5:
        return None, "a table needs 2 to 5 columns"
    specific = bid_specific([a.title, a.task, *a.columns, *a.lookups], names)
    if specific:
        return None, ("the title, task, columns and lookups are kept for any bid, so they must not hold this bid's names or "
                      f"figures; take out {', '.join(dict.fromkeys(specific))}")
    out: Rec = {**a.model_dump(), "fact_ids": [*dict.fromkeys(a.fact_ids)]}
    return out, ""


def _parsed(content: object) -> object:
    try:
        return json.loads(content) if isinstance(content, str) else content
    except json.JSONDecodeError:
        return None


def _state(agent: Agent, request: str, events: _Events) -> TurnState:
    tlog = TurnLog(events, "widget")
    ctx = Ctx(agent.ledger, agent.summaries, tlog=tlog, vectors=agent.vectors, exploring=True)
    return TurnState(agent, agent.store, tlog, ctx, request, [], "", cache_key(agent.ledger.bid.folder), {}, [], None)


async def _round(s: TurnState, ask: list[ChatMessage], *, round_no: int, specs: list[ToolSpec]) -> tuple[list[ToolCall], str]:
    calls: list[ToolCall] = []
    said: list[str] = []
    async for item in stream_logged(s.agent.model, ask, specs, tlog=s.tlog, plan=CallPlan("widget_explore", round_no, s.cache_key)):
        if isinstance(item, ToolCall):
            calls.append(item)
        else:
            said.append(item)
    return calls, "".join(said)


async def _answer(s: TurnState, c: ToolCall, *, round_no: int, made: Made, names: Sequence[str]) -> Rec:
    """What the model is told about one call; a proposal that holds is kept in `made`."""
    if c.name == "propose_widget":
        try:
            raw = json.loads(c.arguments or "{}")
        except json.JSONDecodeError:
            raw = {}
        got, problem = check(raw if isinstance(raw, dict) else {}, seen=made.seen, names=names)
        if got is None:
            made.problems.append(problem)
            return {"error": problem}
        made.proposal = got
        return {"ok": True}
    if c.name not in READ_TOOLS:
        return {"error": "only the tools that read, and propose_widget"}
    run = await run_logged(s, c, round_no)
    made.seen |= fact_ids_in(run.result)
    return run.result


async def make_widget(agent: Agent, request: str) -> Made:
    """Look the facts up for what the reader asked, then propose the widget. Spends model calls."""
    events = _Events()
    s = _state(agent, request, events)
    made = Made(None)
    names = proper_names([f for f in agent.ledger.state().facts if not f.get("deleted")])
    started = time.monotonic()
    ask: list[ChatMessage] = [system_msg(fill(EXPLORE, rounds=str(ROUNDS))), user_msg(request)]
    async for _ in break_down(s, ask):
        pass
    made.seen |= {i for m in ask if m.get("role") == "tool" for i in fact_ids_in(_parsed(m.get("content")))}
    for round_no in range(1, ROUNDS + 3):  # the last two may only propose: one to propose, one to fix what was sent back
        last = round_no > ROUNDS
        if last:
            ask.append(system_msg(LAST_ROUND))
        calls, said = await _round(s, ask, round_no=round_no, specs=[PROPOSE_SPEC] if last else SPECS)
        if not calls:
            break
        ask.append(assistant_calls(said, calls))
        for c in calls:
            ask.append(tool_msg(c.id, await _answer(s, c, round_no=round_no, made=made, names=names)))
        if made.proposal is not None:
            break
    made.totals = {**s.tlog.totals, "seconds": round(time.monotonic() - started, 1)}
    made.log = events.entries
    return made
