"""The tool loop: rounds of the model asking for tools, the tools running, and the final reply.

A turn stops when the model answers without a tool call, when it calls ask_customer (its card is the reply), or after MAX_ROUNDS
rounds (PLAN_ROUNDS when a plan is carried out). On the last round the tools are still sent, switched off, so the request starts the same and stays cached, and the model must
answer with what it found; the turn then ends with the error `Stopped after N rounds of tool calls.`. A plan's answer that comes while changes the plan lists were never made is sent back once
(`guards.unmade`); if they are still not made when the turn ends, the reply says which. The loop runs without reasoning (gpt-6-luna rejects tools together with a reasoning effort); the
reply after a tool round is written again by the compose call with reasoning on and no tools, and the draft is the fallback.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterator
from contextlib import aclosing
from dataclasses import dataclass, field

from ..domain.records import Rec, text
from ..llm import ToolCall, ToolSpec
from ..text import clip
from ..text.templates import fill
from .calls import CallPlan, assistant_calls, assistant_msg, stream_logged, system_msg, tool_msg, user_msg
from .ctx import Ctx
from .guards import unmade
from .plan import Step, change_ids
from .planprompts import NOT_MADE, NOT_MADE_NOTE
from .report import not_made
from .prompt import COMPOSE_INSTRUCTION, WRAP_UP, compose_note
from .state import TurnState
from .toolrun import run_with_progress
from .tools import BY_NAME, ToolRun, UPDATE_PLAN_TOOL, offered_specs
from .tools_ask import ASK_CUSTOMER

MAX_ROUNDS = 8  # a turn with no plan
PLAN_ROUNDS = 16  # a turn that carries out a plan: a written plan over many facts needs more lookups


@dataclass
class Round:
    """What one round of the loop gave."""

    number: int  # 0-based
    last: bool
    held: bool  # the text of the call is held back for compose: the round follows a tool round and there is a compose step
    rerun: bool = False  # compose gave nothing, so the round is run again and its text is shown
    calls: list[ToolCall] = field(default_factory=list)
    said: list[str] = field(default_factory=list)  # the text of the call, with the tool calls or without
    draft: list[str] = field(default_factory=list)  # text held back that came after a tool call (shown with the calls)
    cut: bool = False  # the stream was closed at its first text piece: the round ended with an answer, compose writes it
    composed: bool = False  # compose wrote the reply of this round
    waiting: bool = False  # the plan was proposed again and must wait for a yes

    @property
    def ends(self) -> bool:
        """The loop ends after this round: the model answered without a tool call, or it was the last round."""
        return not self.calls or self.last


async def _compose(s: TurnState, number: int) -> AsyncIterator[str]:
    """The final reply written with reasoning: the same messages plus COMPOSE_INSTRUCTION, no tools. A failure is logged and
    ends the stream (the caller runs the round again)."""
    effort = s.effort
    assert effort is not None
    note = compose_note(s.route.kind if s.route else None)
    ask = [*s.messages, user_msg(COMPOSE_INSTRUCTION + (" " + note if note else ""))]
    plan = CallPlan("compose", number, s.cache_key, effort=effort, extra={"compose": True, "effort": effort})
    try:
        async for item in stream_logged(s.agent.model, ask, [], tlog=s.tlog, plan=plan):
            if isinstance(item, str):
                yield item
    except Exception:
        pass  # stream_logged logged it as compose_error


def _cuts(s: TurnState, r: Round) -> bool:
    """The stream of a held round is closed at its first text piece: compose writes the reply, so what the model goes on to
    write is thrown away. Safe because a reply that starts with text ends with it: of 213 logged loop calls none gave text and
    then a tool call (chat-speed-review 4.1); a call that starts with a tool call is not cut (`_stream_round`), and were
    one ever lost here, compose still answers from the same messages. Not while a plan's listed changes are unmade and the
    answer would be sent back (`_send_back`): that answer is added to the conversation, and a fragment of it would tell the
    model nothing."""
    return r.held and (r.last or s.ctx.unmade_sent or not unmade(s.ctx))


async def _stream_round(s: TurnState, r: Round, specs: list[ToolSpec]) -> AsyncIterator[Rec]:
    """Stream the model's answer of one round. After a tool round the text is held back for the compose call: a reply that comes
    with no tool calls is cut at its first text piece (`_cuts`), and compose writes it."""
    if r.last and not r.rerun:  # out of tool rounds: no tools, so the model must answer with what it has found
        s.messages.append(system_msg(WRAP_UP))
    plan = CallPlan("final" if r.last else "loop", r.number + 1, s.cache_key, allow_tools=not r.last)
    async with aclosing(stream_logged(s.agent.model, s.messages, specs, tlog=s.tlog, plan=plan)) as stream:
        async for item in stream:
            if isinstance(item, ToolCall):
                r.calls.append(item)
                continue
            r.said.append(item)
            if not r.held:
                yield s.say(item)
            elif r.calls:  # text after a tool call: shown with the calls (`_reply`)
                r.draft.append(item)
            elif item.strip() and _cuts(s, r):
                r.cut = True
                plan.extra["cut"] = True  # the call's log line says so: closed here, it gets no token count and no `model`
                return


async def _reply(s: TurnState, r: Round, specs: list[ToolSpec]) -> AsyncIterator[Rec]:
    """After a tool round: show the text that came after the model's tool calls; else compose writes the reply. When compose
    gave nothing to a cut round, the round is run again and shows what the model writes (`r` becomes that run, as in
    `_all_ticked`)."""
    if not r.held:
        return
    if r.calls:  # text that comes with tool calls is shown, as without a hold
        if r.draft:
            yield s.say("".join(r.draft))
        return
    async for delta in _compose(s, r.number + 1):
        r.composed = True
        yield s.say(delta)
    if r.cut and not r.composed:
        r.held, r.rerun, r.cut, r.said = False, True, False, []
        async for event in _stream_round(s, r, specs):
            yield event


def _others(r: Round) -> int:
    """The calls of the round that are not ask_customer: it is refused unless it is alone."""
    return len([c for c in r.calls if c.name != ASK_CUSTOMER])


def _until_asked(ctx: Ctx, calls: list[ToolCall]) -> Iterator[ToolCall]:
    """The calls in order, ending after the one that asked the customer: the card ends the turn, so nothing after it runs."""
    for c in calls:
        yield c
        if ctx.asked is not None:
            return


async def _execute(s: TurnState, r: Round) -> AsyncIterator[Rec]:
    """Run the tool calls of a round in order, adding each result to the conversation; yield what the interface shows."""
    ctx = s.ctx
    ctx.other_calls = _others(r)
    for c in _until_asked(ctx, r.calls):
        before = len(ctx.conflict_ids)
        done: list[ToolRun] = []
        async with aclosing(run_with_progress(s, c, r.number + 1, done=done)) as running:
            async for progress in running:
                yield progress  # a line the tool said, at once
        run = done[0]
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
            s.agent.holder.notify_change(s.agent.ledger)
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
    route.changes, route.assumed, route.kind = proposed.changes, proposed.assumed, proposed.kind or route.kind
    route.ask_reason = planning.why_ask(route.changes, route.assumed, kind=route.kind, conflict=s.ctx.named_conflict)
    ctx.plan = route.steps
    ctx.plan_changes = change_ids(route.changes)
    if route.ask_reason:
        r.waiting = True
        return
    yield s.plan_event()


def _budget(s: TurnState) -> tuple[int, list[ToolSpec]]:
    """How many rounds of tools the turn may use, and the tool list every call sends."""
    planned = bool(s.ctx.plan)
    return s.agent.rounds or (PLAN_ROUNDS if planned else MAX_ROUNDS), offered_specs(s.agent.offered, planned)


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
    that claims them. Each is named in words (a fact's text, a conflict's title, a matrix row's buyer ID): an internal ID in brackets
    is stripped from the reply, which left the list empty."""
    left = unmade(s.ctx)
    if not left:
        return []
    s.tlog.log("unmade_changes", ids=[*left], sent_back=False)
    shown = [clip(x["label"], 100) for x in not_made(s.ctx, s.route) if text(x, "label")]
    if not shown:
        return []
    return [s.say(NOT_MADE_NOTE.format(ids="; ".join(f"\u201c{n}\u201d" for n in shown)))]


def _all_ticked(s: TurnState, r: Round) -> bool:
    """The round only ticked steps off, every step is done, and every listed change is made: nothing is left to look up or
    change, so the reply is written at once (DECISIONS 9.26). Before, one more loop call wrote a draft that compose then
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
    written by compose, or by the model itself when compose gives nothing again."""
    s.composed = False
    if r.waiting:
        s.waiting = True
        return
    if s.ctx.asked is not None:  # the card is the reply: its question, after any text already shown
        yield s.say(("\n\n" if s.text_parts else "") + text(s.ctx.asked, "question"))
        return
    if not _all_ticked(s, r):
        return
    async for event in answer(s, number + 2):
        yield event
    if s.composed:
        for event in _not_made_note(s):
            yield event


def _end(s: TurnState, r: Round, limit: int) -> list[Rec]:
    """The loop ends: the model answered, or this was the last call, which runs only when every round before it called tools: the
    rounds ran out, and the error says so beside the answer written with the tools switched off (CHAT.md section 6). The listed
    changes still not made are said in the reply."""
    if r.last:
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
        async for event in _reply(s, r, specs):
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
