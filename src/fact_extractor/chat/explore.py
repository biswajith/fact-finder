"""Looking before planning, and writing the plan.

The model looks up what the plan depends on: only tools that read run (the others are refused while `ctx.exploring`; `ask_customer`
is the exception: it ends the turn with a card of choices, no plan, DECISIONS 9.40), for
EXPLORE_ROUNDS rounds; in one more round only `propose_plan` runs ("a model does not count its rounds", seen live 2026-11-24).
The plan comes from `propose_plan`, or from a JSON plan the model writes instead; failing both, from one more call with no tools
that must write it as JSON. `ctx.proposed` is set, or left None. The lookups and their results are added to the conversation, so
the same turn can carry the plan out with them in view.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence

from ..llm import ChatMessage, ToolCall
from ..domain.records import Rec
from ..settings import Settings
from . import ask as card
from .breakdown import break_down
from .calls import CallPlan, assistant_calls, stream_logged, system_msg, tool_msg
from .ctx import Proposal
from .plan import KINDS, Step, parse_changes, parse_findings, parse_plan
from .planprompts import LAST_ROUND, explore_prompt, propose_json_prompt
from .state import TurnState
from .tools_ask import ASK_CUSTOMER
from .toolrun import run_logged
from .tools import offered_reads, offered_specs
from .tools_plan import plan_changes
from .tools_write import guessed_keys
from .winners import follow, pairs_in

EXPLORE_ROUNDS = 4  # rounds of lookups before the plan; one more round may only propose it


def written(s: TurnState, raw: str, steps: list[str]) -> Proposal | None:
    """A plan the model wrote as text: its steps, findings, changes (the ones that are wrong are left out) and assumptions. A plan
    that guesses which value the customer means (`guessed_keys`) cannot be sent back to the model, so it is not kept: the turn
    ends with the safety card built from the keys it could mean (None is returned, `ctx.asked` is set)."""
    assumed = parse_findings(raw, "assumed")[:400]
    guessed = guessed_keys(s.ctx, assumed, steps)
    if guessed:
        s.ctx.ambiguous_keys = guessed
        s.ctx.asked = card.safety_card(s.agent.ledger.state(), guessed)
        return None
    kind = parse_findings(raw, "kind")
    return Proposal(steps=steps, findings=parse_findings(raw), changes=plan_changes(s.ctx, parse_changes(raw), strict=False),
                    assumed=assumed, kind=kind if kind in KINDS else "")


def _text_plan(s: TurnState, said: str) -> None:
    """A plan answered as text in place of lookups: its findings are not kept."""
    found = parse_plan(said)
    s.ctx.proposed = written(s, said, found) if found else None
    if s.ctx.proposed is not None:
        s.ctx.proposed.findings = ""


async def _round(s: TurnState, ask: list[ChatMessage], round_no: int) -> tuple[list[ToolCall], str]:
    """One lookup round: the tool calls the model asked for, and the text it wrote."""
    calls: list[ToolCall] = []
    said: list[str] = []
    plan = CallPlan("plan_explore", round_no, s.cache_key)
    async for item in stream_logged(s.agent.model, ask, offered_specs(s.agent.offered, True), tlog=s.tlog, plan=plan):
        if isinstance(item, ToolCall):
            calls.append(item)
        else:
            said.append(item)
    return calls, "".join(said)


async def lookups(s: TurnState, ask: list[ChatMessage], *, followed: bool = False) -> AsyncIterator[Rec]:
    """Up to EXPLORE_ROUNDS rounds of lookups, then a round in which only propose_plan runs. Yields the tool events. After
    the first round whose results name a replaced fact, what the fact that won points to is looked up (`winners`), unless
    `followed` says it already was."""
    ctx = s.ctx
    seen: set[str] = set()
    for round_no in range(1, EXPLORE_ROUNDS + 2):
        if round_no > EXPLORE_ROUNDS:
            ctx.proposing = True
            ask.append(system_msg(LAST_ROUND))
        calls, said = await _round(s, ask, round_no)
        if not calls:
            _text_plan(s, said)
            return
        ask.append(assistant_calls(said, calls))
        results: list[Rec] = []
        ctx.other_calls = len([c for c in calls if c.name != ASK_CUSTOMER])  # ask_customer is refused unless it is alone
        for c in calls:
            run = await run_logged(s, c, round_no)
            ask.append(tool_msg(c.id, run.result))
            results.append(run.result)
            yield run.event
            if ctx.asked is not None:  # the card ends the turn: no more lookups, no plan, nothing after it in the round runs
                return
        if ctx.proposed:
            return
        if not followed and round_no < EXPLORE_ROUNDS:
            pairs = pairs_in(s, results, seen)
            if pairs:
                followed = True
                async for event in follow(s, ask, pairs):
                    yield event


async def _none() -> AsyncIterator[Rec]:
    return
    yield


async def _json_plan(s: TurnState, ask: Sequence[ChatMessage]) -> None:
    """Out of rounds, or it answered without a plan: write it now, with no tools (they stay in the request, switched off). Not when
    there is a plan, or a card of choices that ends the turn."""
    if s.ctx.proposed is not None or s.ctx.asked is not None:
        return
    asked = [*ask, system_msg(propose_json_prompt())]
    said = [i async for i in stream_logged(s.agent.model, asked, offered_specs(s.agent.offered, True), tlog=s.tlog,
                                           plan=CallPlan("plan_heavy", None, s.cache_key, allow_tools=False)) if isinstance(i, str)]
    raw = "".join(said)
    found, question = parse_plan(raw), parse_findings(raw, "question")
    if found:
        s.ctx.proposed = written(s, raw, found)
    elif question:
        s.ctx.proposed = Proposal(question=question)


async def explore(s: TurnState, ask: list[ChatMessage], *, new_question: bool = False) -> AsyncIterator[Rec]:
    """Look up what the plan depends on, then propose it. `ask` is the conversation so far; the lookups are added to it. A
    new question is first broken into the parts its answer is made of, each searched (`breakdown.break_down`)."""
    ask.append(system_msg(explore_prompt(offered_reads(s.agent.offered), EXPLORE_ROUNDS)))
    s.ctx.exploring, s.ctx.proposed = True, None
    try:
        start = len(ask)
        if new_question and (s.agent.settings or Settings.load()).chat_breakdown:
            async for event in break_down(s, ask):
                yield event
        # the breakdown's search may already name a replaced fact, and the planner may plan without a lookup of its own
        pairs = pairs_in(s, [c for m in ask[start:] if m.get("role") == "tool" and isinstance(c := m.get("content"), str)], set())
        async for event in follow(s, ask, pairs) if pairs else _none():
            yield event
        async for event in lookups(s, ask, followed=bool(pairs)):
            yield event
        await _json_plan(s, ask)
    finally:
        s.ctx.exploring = s.ctx.proposing = False
        s.ctx.tools_run = 0  # the plan was written from these lookups: revising it needs something found later


def take(s: TurnState, proposal: Proposal) -> None:
    """Make the proposal the plan of the route: its steps, findings, changes and assumptions."""
    route = s.route
    assert route is not None
    route.steps = [Step(t) for t in proposal.steps]
    route.findings = proposal.findings
    route.changes = proposal.changes
    route.assumed = proposal.assumed
    route.kind = proposal.kind
    route.ask_reason = ""


async def write_plan(s: TurnState) -> AsyncIterator[Rec]:
    """Write the plan again (the customer asked for changes): fill the route's steps, findings and changes, or its question. A
    plan that could not be written leaves them empty. Yields the events of the lookups."""
    route = s.route
    assert route is not None
    route.steps, route.findings, route.question = [], "", ""
    route.changes, route.ask_reason, route.assumed, route.kind = [], "", "", ""
    async for event in explore(s, list(s.messages)):
        yield event
    proposed = s.ctx.proposed
    if s.ctx.asked is not None:  # a card of choices replaces the plan
        return
    if proposed is not None and proposed.question:
        route.question, route.kind = proposed.question, proposed.kind
    elif proposed is not None:
        take(s, proposed)
    else:
        route.add_note("planning call gave no steps")
