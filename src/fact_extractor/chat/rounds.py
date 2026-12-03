"""The tool loop: rounds of the model asking for tools, the tools running, and the final reply.

A turn stops when the model answers without a tool call, or after MAX_ROUNDS rounds (PLAN_ROUNDS when a plan is carried out). On
the last round the tools are still sent, switched off, so the request starts the same and stays cached, and the model must
answer with what it found. A plan's answer that comes while changes the plan lists were never made is sent back once
(`guards.unmade`); if they are still not made when the turn ends, the reply says which. The loop runs without reasoning (gpt-6-luna rejects tools together with a reasoning effort); the
reply after a tool round is written again by the compose call with reasoning on and no tools, and the draft is the fallback.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass, field

from ..domain.records import Rec
from ..llm import ToolCall, ToolSpec
from ..text.templates import fill
from .calls import CallPlan, assistant_calls, assistant_msg, stream_logged, system_msg, tool_msg, user_msg
from .guards import unmade
from .plan import Step, change_ids
from .planprompts import NOT_MADE, NOT_MADE_NOTE
from .prompt import COMPOSE_INSTRUCTION, WRAP_UP
from .state import TurnState
from .toolrun import run_logged
from .tools import BY_NAME, UPDATE_PLAN_TOOL, PLAN_TOOL_SPECS, TOOL_SPECS
from .tools_matrix import rows_of

MAX_ROUNDS = 8  # a turn with no plan
PLAN_ROUNDS = 16  # a turn that carries out a plan: a written plan over many facts needs more lookups


@dataclass
class Round:
    """What one round of the loop gave."""

    number: int  # 0-based
    last: bool
    held: bool  # the text of the call is held back as a draft: the round follows a tool round and there is a compose step
    calls: list[ToolCall] = field(default_factory=list)
    said: list[str] = field(default_factory=list)  # the text of the call, with the tool calls or without
    draft: list[str] = field(default_factory=list)  # the text held back for the compose call
    waiting: bool = False  # the plan was proposed again and must wait for a yes

    @property
    def ends(self) -> bool:
        """The loop ends after this round: the model answered without a tool call, or it was the last round."""
        return not self.calls or self.last


async def _compose(s: TurnState, number: int) -> AsyncIterator[str]:
    """The final reply written with reasoning: the same messages plus COMPOSE_INSTRUCTION, no tools. A failure is logged and
    ends the stream (the caller falls back to the draft)."""
    effort = s.effort
    assert effort is not None
    ask = [*s.messages, user_msg(COMPOSE_INSTRUCTION)]
    plan = CallPlan("compose", number, s.cache_key, effort=effort, extra={"compose": True, "effort": effort})
    try:
        async for item in stream_logged(s.agent.model, ask, [], tlog=s.tlog, plan=plan):
            if isinstance(item, str):
                yield item
    except Exception:
        pass  # stream_logged logged it as compose_error


async def _stream_round(s: TurnState, r: Round, specs: list[ToolSpec]) -> AsyncIterator[Rec]:
    """Stream the model's answer of one round. After a tool round the text is held back as a draft, so a reply that comes with
    no tool calls can be written again by the compose call."""
    if r.last:  # out of tool rounds: no tools, so the model must answer with what it has found
        s.messages.append(system_msg(WRAP_UP))
    plan = CallPlan("final" if r.last else "loop", r.number + 1, s.cache_key, allow_tools=not r.last)
    async for item in stream_logged(s.agent.model, s.messages, specs, tlog=s.tlog, plan=plan):
        if isinstance(item, ToolCall):
            r.calls.append(item)
            continue
        r.said.append(item)
        if r.held:
            r.draft.append(item)
        else:
            yield s.say(item)


async def _reply(s: TurnState, r: Round) -> AsyncIterator[Rec]:
    """After a tool round: show the held draft when the model went on to call tools; else write the reply again, with the draft
    as the fallback."""
    if not r.held:
        return
    if r.calls:  # text that comes with tool calls is shown, as without a hold
        if r.draft:
            yield s.say("".join(r.draft))
        return
    composed = False
    async for delta in _compose(s, r.number + 1):
        composed = True
        yield s.say(delta)
    if not composed and r.draft:
        yield s.say("".join(r.draft))


async def _execute(s: TurnState, r: Round) -> AsyncIterator[Rec]:
    """Run the tool calls of a round in order, adding each result to the conversation; yield what the interface shows."""
    ctx = s.ctx
    for c in r.calls:
        before = len(ctx.conflict_ids)
        run = await run_logged(s, c, r.number + 1)
        s.messages.append(tool_msg(c.id, run.result))
        yield run.event
        if s.route is not None and c.name == UPDATE_PLAN_TOOL.name and run.event["ok"]:
            yield s.plan_event()
        if s.route is not None and s.agent.planning is not None and ctx.replanned and ctx.proposed:
            async for event in _replan(s, r):
                yield event
            if r.waiting:
                return
        if run.changed:
            s.agent.summaries.notify_change(s.agent.ledger)
            yield {"type": "changed", "what": [*BY_NAME[c.name].changes]}
        for cid in ctx.conflict_ids[before:]:
            yield {"type": "conflict", "conflict_id": cid}


async def _replan(s: TurnState, r: Round) -> AsyncIterator[Rec]:
    """The plan was proposed again with more changes: it is the plan now, and may have to wait for a yes."""
    ctx, route, planning, proposed = s.ctx, s.route, s.agent.planning, s.ctx.proposed
    assert route is not None and planning is not None and proposed is not None
    ctx.replanned = False
    route.steps = [Step(t) for t in proposed.steps]
    route.findings = proposed.findings or route.findings
    route.changes, route.assumed = proposed.changes, proposed.assumed
    route.ask_reason = planning.why_ask(route.changes, route.assumed)
    ctx.plan = route.steps
    ctx.plan_changes = change_ids(route.changes)
    if route.ask_reason:
        r.waiting = True
        return
    yield s.plan_event()


def _budget(s: TurnState) -> tuple[int, list[ToolSpec]]:
    """How many rounds of tools the turn may use, and the tool list every call sends."""
    return (PLAN_ROUNDS, PLAN_TOOL_SPECS) if s.ctx.plan else (MAX_ROUNDS, TOOL_SPECS)


def _holds(s: TurnState, number: int) -> bool:
    """After a tool round the draft is held back, when there is a compose step to write the reply again; so is the first
    round of a plan that lists changes, whose answer may have to be sent back for changes it did not make."""
    return (number > 0 or bool(s.ctx.plan_changes)) and s.effort is not None


def _send_back(s: TurnState, r: Round) -> bool:
    """An answer that ends the plan while changes it lists were never made goes back to the model, once per turn: it said
    rows were confirmed that no tool had confirmed (matrix-confirm, 2026-12-02)."""
    if r.calls or r.last or s.ctx.unmade_sent:
        return False
    left = unmade(s.ctx)
    if not left:
        return False
    s.ctx.unmade_sent = True
    s.tlog.log("unmade_changes", ids=[*left], sent_back=True)
    s.messages += [assistant_msg("".join(r.said)), system_msg(fill(NOT_MADE, ids=", ".join(left)))]
    return True


def _not_made_note(s: TurnState) -> list[Rec]:
    """At the end of the loop, the listed changes still not made, said in the reply: the customer must not read an answer
    that claims them. Facts and conflicts by their IDs, matrix rows by the buyer's ID."""
    left = unmade(s.ctx)
    if not left:
        return []
    s.tlog.log("unmade_changes", ids=[*left], sent_back=False)
    rows = rows_of(s.ctx) if any(c.op == "matrix" for c in (s.route.changes if s.route else [])) else {}
    shown = [rows[i] if i in rows else f"[{i}]" for i in left]
    return [s.say(NOT_MADE_NOTE.format(ids=", ".join(shown)))]


def _all_ticked(s: TurnState, r: Round) -> bool:
    """The round only ticked steps off, every step is done, and every listed change is made: nothing is left to look up or
    change, so the reply is written at once (DECISIONS 9.33). Before, one more loop call wrote a draft that compose then
    replaced: 1 to 3 s a turn, and once 24 s when OpenAI was slow."""
    plan = s.ctx.plan
    return (s.effort is not None and bool(r.calls) and all(c.name == UPDATE_PLAN_TOOL.name for c in r.calls)
            and bool(plan) and all(st.done for st in plan or []) and not unmade(s.ctx))


async def answer(s: TurnState, number: int) -> AsyncIterator[Rec]:
    """The reply written by the compose call, with no draft before it. Sets `s.composed` when it gave text."""
    async for delta in _compose(s, number):
        s.composed = True
        yield s.say(delta)


async def _tools(s: TurnState, r: Round, number: int) -> AsyncIterator[Rec]:
    """Run the round's tools, then see whether the turn ends here (`_after_tools`)."""
    async for event in _execute(s, r):
        yield event
    async for event in _after_tools(s, r, number):
        yield event


async def _after_tools(s: TurnState, r: Round, number: int) -> AsyncIterator[Rec]:
    """After a round's tools: the plan proposed again must wait (`s.waiting`); or every step is done, and compose writes the
    reply now (`s.composed`). A compose that gives nothing leaves both False, and the loop goes on to a round whose reply is
    the draft."""
    s.composed = False
    if r.waiting:
        s.waiting = True
        return
    if not _all_ticked(s, r):
        return
    async for event in answer(s, number + 2):
        yield event
    if s.composed:
        for event in _not_made_note(s):
            yield event


def _end(s: TurnState, r: Round, limit: int) -> list[Rec]:
    """The loop ends: an answer, or the rounds ran out. The listed changes still not made are said in the reply."""
    if r.calls:
        s.error = f"Stopped after {limit} rounds of tool calls."
    return _not_made_note(s)


async def run_rounds(s: TurnState) -> AsyncIterator[Rec]:
    """The loop. Sets `s.error` when the rounds ran out, and `s.waiting` when the plan was proposed again and must wait for a yes."""
    limit, specs = _budget(s)
    for number in range(limit + 1):
        r = Round(number, number == limit, _holds(s, number))
        async for event in _stream_round(s, r, specs):
            yield event
        if _send_back(s, r):
            continue
        async for event in _reply(s, r):
            yield event
        if r.ends:
            for event in _end(s, r, limit):
                yield event
            return
        s.messages.append(assistant_calls("".join(r.said), r.calls))
        async for event in _tools(s, r, number):
            yield event
        if s.stopped:
            return
