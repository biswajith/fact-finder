"""The turn: what happens to one customer message, as an explicit state machine.

    START ──> JUDGE ──> CANCEL  ──────────────────────────────────────────> FINISH
      │          │ ├──> APPROVE ───────────────────────────────────> RUN ─> FINISH
      │          │ ├──> REVISE ──> ASK ────────────────────────────────────> FINISH
      │          │ └──> EXPLORE ─┐
      ├──────────────> EXPLORE ──┼──> ASK ──────────────────────────────────> FINISH
      │                          ├──> SHOW ──> RUN ──> WAIT ────────────────> FINISH
      │                          └──> RUN ───────────> FINISH
      └──────────────> RUN (no planning: the plain tool loop)

- START stores the customer's message before anything else, so a dropped connection loses nothing.
- JUDGE sorts the reply to a plan that was waiting (approve, revise, cancel, or a new request) with the Decisions API.
- EXPLORE looks up what the plan depends on (at most 4 read-only rounds) and proposes it; a plan that must wait for a yes (or a
  question to the customer, or a card of choices from `ask_customer` called while exploring: no plan then) goes to ASK, one that
  need not goes to SHOW, no plan at all runs as the plain loop.
- SHOW tells the customer the plan; RUN carries it out (at most 16 rounds with tools, then one call with them switched off) and writes the reply
  with the compose call; WAIT is a plan proposed again in RUN that now needs a yes.
- FINISH cleans the answer, stores it, closes the log and ends the stream with `done`. Any failure goes to FINISH too: the stream
  always ends with `done`.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from enum import Enum

from ..domain.records import Rec, recs, sub, text
from ..domain.types import Json
from ..ledger import entries
from ..llm import ChatMessage, ModelUnavailable
from ..settings import Settings
from ..text import clip_json
from . import ask as card
from .agent import Agent
from ..outline.stored import stored_outlines
from ..summaries.table import stored_tables
from ..summaries.writeup import stored_writeups
from .blocks import clean_blocks
from .calls import assistant_msg, system_msg, user_msg
from .calendars import stored_calendars
from .charts import stored_charts
from .contents import contents_text, maps_of, places_of, purposes_of
from .ctx import Ctx
from .faults import of_turn, stored_ids, without_raw_codes
from .explore import explore, take, write_plan
from .fastpath import answers_now, carried_ids
from .history import cache_key, model_history
from .actingas import acting_as_note
from .onscreen import on_screen, outline_edits_of
from .log import TurnLog
from .plan import (
    ASKED, AWAITING, Route, asked_prompt, asked_route, ask_text, change_ids, taking_text, execute_prompt, conflict_picked_prompt, conflict_talk_prompt, outline_picked_prompt, pending_plan, picked_prompt,
    shown_plan,
)
from .planprompts import ANSWER_NOW, APPROVED_PROMPT, CANCELLED, NO_PLAN, PLANNING_OVER, REVISE_PROMPT
from .prompt import state_message, system_prompt
from .report import build as build_report
from .rounds import answer, run_rounds
from .search import documents_of
from .state import TurnState
from .tools_outline import clicked
from .tools_read import carried_rows

JUDGE_CONTEXT_MESSAGES = 6  # recent chat messages the feedback judge sees, each clipped
JUDGE_CONTEXT_CHARS = 600


class Stage(Enum):
    START = "start"
    JUDGE = "judge"
    CANCEL = "cancel"
    APPROVE = "approve"
    REVISE = "revise"
    EXPLORE = "explore"
    ASK = "ask"
    SHOW = "show"
    RUN = "run"
    WAIT = "wait"
    FINISH = "finish"
    DONE = "done"


S = Stage
TRANSITIONS: dict[Stage, frozenset[Stage]] = {
    S.START: frozenset({S.JUDGE, S.EXPLORE, S.RUN}),
    S.JUDGE: frozenset({S.CANCEL, S.APPROVE, S.REVISE, S.EXPLORE}),
    S.CANCEL: frozenset({S.FINISH}),
    S.APPROVE: frozenset({S.RUN}),
    S.REVISE: frozenset({S.ASK, S.SHOW}),
    S.EXPLORE: frozenset({S.ASK, S.SHOW, S.RUN}),
    S.ASK: frozenset({S.FINISH}),
    S.SHOW: frozenset({S.RUN, S.FINISH}),
    S.RUN: frozenset({S.WAIT, S.FINISH}),
    S.WAIT: frozenset({S.FINISH}),
    S.FINISH: frozenset({S.DONE}),
    S.DONE: frozenset(),
}


def _picked_note(ctx: Ctx, ask: Rec, option: Rec) -> ChatMessage:
    """What the model is told of a click on the chat's own card, and what the click allows this turn: a value key named by it is not refused
    as ambiguous; on the card of "our company rule or the bid's own", the bid's own lets a change to it run, our rule changes nothing."""
    picked = text(option, "id")
    if card.is_rule_card(ask) and picked.startswith(card.RULE_PREFIX):
        return system_msg(card.picked_rule_prompt(option))
    if card.is_rule_card(ask):
        ctx.own_picked.add(picked)
    elif text(ask, "kind") == "value":
        ctx.chosen.add(picked)
    return system_msg(picked_prompt(picked, text(option, "label")))


def message(role: str, text: str, *, tools: list[Rec] | None = None, conflict_ids: list[str] | None = None) -> Rec:
    """A message as the chat stores it."""
    steps: list[Json] = [*(tools or [])]
    cids: list[Json] = [*(conflict_ids or [])]
    return {"id": entries.new_id("m_"), "role": role, "at": entries.now(), "text": text, "tools": steps, "conflict_ids": cids}


def judge_context(history: list[dict[str, str]], state: str) -> str:
    """What the feedback judge sees besides the reply: the last few messages, clipped, and the state."""
    lines = [f"{m['role'].upper()}: {str(clip_json(m['content'] or ''))[:JUDGE_CONTEXT_CHARS]}" for m in history[-JUDGE_CONTEXT_MESSAGES:]]
    return "RECENT CONVERSATION\n" + ("\n".join(lines) or "(none)") + f"\n\nWORKSPACE\n{state}"


def as_messages(history: list[dict[str, str]]) -> list[ChatMessage]:
    return [user_msg(m["content"]) if m["role"] == "user" else assistant_msg(m["content"]) for m in history]


def _report_ids(reply: Rec) -> Rec:
    """The report as the log keeps it: the IDs changed and the IDs not made; nothing when the reply has no report."""
    report = sub(reply, "report")
    if not report:
        return {}
    return {"report": {"changed": [text(c, "id") for c in recs(report, "changed")], "not_made": [text(n, "id") for n in recs(report, "not_made")]}}


class Turn:
    """One customer message, from START to DONE. `trace` lists the stages it went through."""

    def __init__(self, agent: Agent, user_text: str, choice: card.Choice | card.OutlineChoice | card.ConflictChoice | card.ConflictTalk | None = None,
                 *, acting_as: str = "") -> None:
        self.agent = agent
        self.acting_as = acting_as  # the role the customer picked under "Acting as"; "" when none
        self.user_text = user_text
        self.choice = choice  # the button of the chat's own card (or of an outline's open question) this message clicks
        self.stage = Stage.START
        self.trace: list[Stage] = [Stage.START]
        self.s: TurnState
        self._streaming: dict[Stage, Callable[[], AsyncIterator[Rec]]] = {
            S.CANCEL: self._cancel, S.APPROVE: self._approve, S.REVISE: self._revise, S.EXPLORE: self._explore,
            S.ASK: self._ask, S.SHOW: self._show, S.RUN: self._run, S.WAIT: self._wait, S.FINISH: self._finish,
        }
        self._quiet: dict[Stage, Callable[[], Awaitable[None]]] = {S.JUDGE: self._judge}

    # --- the machine ------------------------------------------------------------------------

    def goto(self, stage: Stage) -> None:
        if stage not in TRANSITIONS[self.stage] and stage is not Stage.FINISH:  # a failure may end the turn from any stage
            raise ValueError(f"a turn cannot go from {self.stage.value} to {stage.value}")
        self.stage = stage
        self.trace.append(stage)

    def begin(self) -> TurnState:
        """Store the customer's message and set the turn up: the history, the state, the messages the model is sent."""
        a = self.agent
        store = a.store
        stored = store.messages()
        history = model_history(stored)
        picked = card.find_choice(stored, self.choice) if isinstance(self.choice, card.Choice) else None  # the API checked it; a bad one fails here too
        # a click on a conflict card is a new request about that conflict, not the answer to a plan that waits: it gets a plan of its own
        fresh = isinstance(self.choice, card.ConflictTalk)
        pending = pending_plan(stored) if a.planning is not None and a.planning.judge is not None and not fresh else None
        asked = asked_route(stored) if a.planning is not None else None
        tlog = TurnLog(store, store.session())
        outline_note = self._outline_click(tlog)  # before the message is stored: a bad click stores nothing
        ids: Rec = {"session_id": tlog.session_id, "turn_id": tlog.turn_id}
        store.append_message({**message("user", self.user_text), **ids})
        tlog.log("user_message", text=self.user_text, acting_as=self.acting_as)
        state_text = state_message(a.ledger.state())
        said = " ".join([m["content"] for m in history if m["role"] == "user"][-4:] + [self.user_text])
        ctx = Ctx(a.ledger, a.holder, checker=a.checker, tlog=tlog, said=said, log_start=len(a.ledger.log()), vectors=a.vectors,
                  cards=a.cards, reading=a.reading, acting_as=self.acting_as, small=a.small)
        ctx.stored_before = stored_ids(a.ledger.bid.paths)
        maps = maps_of(a.ledger)  # built once a turn
        ctx.places = places_of(maps)
        contents = contents_text(maps, documents_of(a.ledger), purposes_of(a.ledger, maps))
        # static prefix (system prompt, the contents page, then history) first, volatile state and the new message last
        shown = on_screen(a.ledger.bid.paths, stored)  # what the customer is looking at: after the state, so the cached prefix is whole
        messages = [system_msg(system_prompt()), *([system_msg(contents)] if contents else []), *as_messages(history),
                    system_msg(state_text), *([system_msg(shown)] if shown else []),
                    system_msg(acting_as_note(self.acting_as)), user_msg(self.user_text)]
        if picked is not None:
            ask, option = picked
            tlog.log("choice", ask_id=text(ask, "ask_id"), option=text(option, "id"))
            messages.append(_picked_note(ctx, ask, option))
        messages.extend(outline_note)  # last: the note about a card's click is the last word, after what is on screen
        if isinstance(self.choice, card.ConflictTalk):
            ctx.named_conflict = self.choice.conflict_id
        effort = (a.settings or Settings.load()).compose_effort
        return TurnState(a, store, tlog, ctx, self.user_text, history, state_text, cache_key(a.ledger.bid.folder), ids, messages,
                         effort, pending, asked)

    def _outline_click(self, tlog: TurnLog) -> list[ChatMessage]:
        """The note that tells the model which button of an outline's open question was clicked, or which clashing picks of a conflict the
        customer handed over; none for any other message. The API checked it; a bad one fails here too."""
        click = self.choice
        if isinstance(click, card.ConflictChoice):
            conflict, clashes = card.conflict_clash(self.agent.ledger.state(), click)
            tlog.log("conflict_choice", conflict_id=click.conflict_id, options=list(click.options))
            return [system_msg(conflict_picked_prompt(conflict, click.options, clashes, words=click.words))]
        if isinstance(click, card.ConflictTalk):
            conflict, made, suggestions = card.conflict_talk(self.agent.ledger, click)
            tlog.log("conflict_talk", conflict_id=click.conflict_id, suggestion=click.suggestion)
            return [system_msg(conflict_talk_prompt(conflict, made, suggestions=suggestions, clicked=click.suggestion))]
        if not isinstance(click, card.OutlineChoice):
            return []
        question, option = clicked(self.agent.ledger.bid.paths, click)
        tlog.log("outline_choice", outline_id=click.outline_id, finding=click.finding, option=click.option)
        return [system_msg(outline_picked_prompt(click.outline_id, question, option))]

    def first(self) -> Stage:
        s = self.s
        if self.agent.planning is None:
            return S.RUN
        if s.pending is not None:
            return S.JUDGE
        self.open_route(None)
        if s.asked is not None and s.asked.read:  # the answer to the chat's own question: explored in full, with what was read before asking
            rows = carried_rows(self.agent.ledger, s.asked.read)
            if rows:
                s.messages.append(system_msg(asked_prompt(s.asked.question, rows)))
        return S.EXPLORE

    def open_route(self, feedback: Rec | None) -> None:
        """A message that is not the answer to a waiting plan gets a plan of its own."""
        route = Route("forced")
        self.s.route = route
        self.s.tlog.log("route", **{k: v for k, v in route.record().items() if k != "steps"})
        if feedback is not None:
            route.feedback = feedback

    async def events(self) -> AsyncIterator[Rec]:
        try:
            self.s = self.begin()
            self.goto(self.first())
        except Exception as e:  # not even the customer's message could be kept: say so, and end the stream
            error = f"{type(e).__name__}: {e}"
            yield {"type": "error", "message": error}
            yield {"type": "done", "message": {**message("assistant", error), "planning": None}}
            return
        while self.stage is not Stage.DONE:
            try:
                if self.stage in self._quiet:
                    await self._quiet[self.stage]()
                else:
                    async for event in self._streaming[self.stage]():
                        yield event
            except Exception as e:  # the stream must still end with `done`
                self.s.error = str(e) if isinstance(e, ModelUnavailable) else f"{type(e).__name__}: {e}"
                if self.stage is not S.FINISH:
                    self.goto(S.FINISH)
                    continue
                yield {"type": "error", "message": self.s.error}  # finishing itself failed
                yield {"type": "done", "message": {**message("assistant", self.s.error), "planning": None}}
                self.goto(S.DONE)

    # --- the stages --------------------------------------------------------------------------

    async def _judge(self) -> None:
        """The customer answered a plan that waited: ask the judge what the reply means."""
        s, planning, pending = self.s, self.agent.planning, self.s.pending
        assert planning is not None and planning.judge is not None and pending is not None
        feedback = await planning.judge.judge(judge_context(s.history, s.state_text), shown_plan(pending), s.user_text)
        s.tlog.log("feedback", plan=shown_plan(pending), **feedback.record(), call=s.tlog.decisions_call(feedback.call))
        if feedback.verdict == "new_request":
            self.open_route(feedback.record())
            self.goto(S.EXPLORE)
            return
        s.route = pending
        s.tlog.log("route", source="plan", note="the reply answers the plan that was waiting")
        pending.feedback = feedback.record()
        self.goto({"cancel": S.CANCEL, "approve": S.APPROVE}.get(feedback.verdict, S.REVISE))

    async def _cancel(self) -> AsyncIterator[Rec]:
        assert self.s.route is not None
        self.s.route.status = "cancelled"
        yield self.s.say(CANCELLED)
        yield self.s.plan_event()
        self.goto(S.FINISH)

    async def _approve(self) -> AsyncIterator[Rec]:
        """The customer said yes: carry out the stored steps."""
        s = self.s
        assert s.route is not None
        s.route.status = "approved"
        s.messages.append(system_msg(APPROVED_PROMPT))
        if s.route.steps:
            s.ctx.plan = s.route.steps
            s.ctx.plan_changes = change_ids(s.route.changes)
            rows = carried_rows(self.agent.ledger, s.route.read)  # the facts planning read, as they stand now
            s.ctx.sent |= {text(r, "fact_id") for r in rows}  # a repeat search returns them as `sent_before` stubs
            s.messages.append(system_msg(execute_prompt(s.ctx.plan, s.route.findings, rows)))
        yield s.plan_event()
        self.goto(S.RUN)

    async def _revise(self) -> AsyncIterator[Rec]:
        """The customer wants the plan changed: write it again with the changes. It waits again only when a new plan would
        (`why_ask`); otherwise it is carried out in this turn."""
        s = self.s
        route, planning = s.route, self.agent.planning
        assert route is not None and planning is not None
        s.messages.append(system_msg(REVISE_PROMPT))
        async for event in write_plan(s):
            yield event
        if s.ctx.asked is None and not route.question and route.steps:
            route.ask_reason = planning.why_ask(route.changes, route.assumed, kind=route.kind, conflict=s.ctx.named_conflict)
            if not route.ask_reason:
                route.status = ""
                s.explored = list(s.messages)  # the conversation the plan runs in (the lookups of writing it are not kept)
                s.ctx.plan = route.steps
                s.ctx.plan_changes = change_ids(route.changes)
                self.goto(S.SHOW)
                return
        self.goto(S.ASK)

    async def _explore(self) -> AsyncIterator[Rec]:
        """Look things up and plan. What the plan would change decides whether the customer says yes first."""
        s = self.s
        route, planning = s.route, self.agent.planning
        assert route is not None and planning is not None
        s.explored = list(s.messages)
        async for event in explore(s, s.explored, new_question=True):
            yield event
        proposed = s.ctx.proposed
        if s.ctx.asked is not None:  # ask_customer (or a text plan that guessed a value) ended exploring: the card is the reply
            self.goto(S.ASK)
        elif proposed is not None and proposed.question:  # the lookups showed it must be asked first
            route.question, route.kind = proposed.question, proposed.kind
            self.goto(S.ASK)
        elif proposed is None:  # no usable plan: the turn runs as the plain tool loop
            route.add_note("planning call gave no steps, ran without a plan")
            yield s.plan_event()
            self.goto(S.RUN)
        else:
            take(s, proposed)
            route.ask_reason = planning.why_ask(route.changes, route.assumed, kind=route.kind, conflict=s.ctx.named_conflict)
            if route.ask_reason:  # what the plan would change means the customer says yes first
                self.goto(S.ASK)
            else:
                s.ctx.plan = route.steps
                s.ctx.plan_changes = change_ids(route.changes)
                s.answer_now = answers_now(proposed, s.explored, composing=s.effort is not None)
                self.goto(S.SHOW)

    async def _ask(self) -> AsyncIterator[Rec]:
        """End the turn with the plan and a question, or a question in place of a plan."""
        s = self.s
        route = s.route
        assert route is not None
        if s.explored:  # not a plan written again after feedback: that keeps what the first turn read
            route.read = carried_ids(s.explored, [*(st.step for st in route.steps), route.findings, route.question])
        if s.ctx.asked is not None:  # the card of choices in place of a plan; `_ask_card` marks the route asked
            yield s.say(text(s.ctx.asked, "question"))
        elif route.question:
            route.status = ASKED  # nothing waits for approval: the answer is routed like any new message
            route.add_note("asked the customer instead of planning")
            yield s.say(route.question)
        elif shown_plan(route):
            route.status = AWAITING
            yield s.say(ask_text(route))
        else:
            route.status = ""
            route.add_note("no plan was written")
            yield s.say(NO_PLAN)
        yield s.plan_event()
        self.goto(S.FINISH)

    def _tell(self, said: str) -> Rec:
        """The plan, told to the customer ahead of the answer: part of the reply the chat stores. A headless turn overrides it."""
        return self.s.say(said)

    async def _show(self) -> AsyncIterator[Rec]:
        """The plan need not wait: tell the customer, and carry it out with the lookups still in view; or, when it is one step
        the lookups already answer (`fastpath`), have compose write the answer at once."""
        s = self.s
        assert s.route is not None and s.ctx.plan is not None
        shown = shown_plan(s.route)
        yield self._tell(taking_text(s.route) + shown + "\n\n")
        if s.answer_now:
            s.messages = [*s.explored, assistant_msg(shown), system_msg(ANSWER_NOW)]
            yield s.plan_event()
            async for event in answer(s, 1):
                yield event
            if s.composed:
                for step in s.ctx.plan:
                    step.done = True
                s.route.add_note("answered from the lookups")
                yield s.plan_event()
                self.goto(S.FINISH)
                return
            s.route.add_note("the answer could not be written at once: carried out the plan")
        s.messages = [*s.explored, assistant_msg(shown), system_msg(f"{PLANNING_OVER}\n\n{execute_prompt(s.ctx.plan)}")]
        yield s.plan_event()
        self.goto(S.RUN)

    async def _run(self) -> AsyncIterator[Rec]:
        s = self.s
        async for event in run_rounds(s):
            yield event
        self.goto(S.WAIT if s.waiting else S.FINISH)

    async def _wait(self) -> AsyncIterator[Rec]:
        """The plan was proposed again with a change that needs a yes: nothing more runs this turn."""
        s = self.s
        assert s.route is not None
        s.route.status = AWAITING
        yield s.say(("\n\n" if s.text_parts else "") + ask_text(s.route))
        yield s.plan_event()
        self.goto(S.FINISH)

    def _report(self, reply: Rec) -> None:
        """Put what the chat changed this turn, and what its plan left unmade, on the reply. A failure leaves it off."""
        try:
            report = build_report(self.s.ctx, self.s.route)
        except Exception:  # the report must never break the chat
            self.s.tlog.write_errors += 1
            return
        if report is not None:
            reply["report"] = report

    def _faults(self, reply: str) -> None:
        """Log what went wrong this turn, one `fault` event each (`faults.py`). A failure leaves them out."""
        try:
            found = of_turn(self.s, reply)
        except Exception:  # the flags must never break the chat
            self.s.tlog.write_errors += 1
            return
        for fault in found:
            self.s.tlog.log("fault", **fault)

    def _ask_card(self) -> tuple[str, str] | None:
        """The card the reply carries, and who wrote its question (DECISIONS 9.40). A turn ends with a card when the model called
        ask_customer, or when set_value refused as Ambiguous and the turn ended with no card: then code builds one from the
        refused keys, and its question is the reply, so the customer never gets the question as prose alone. The next message
        is routed as the answer to it (status ASKED), whatever path the turn took. None when there is no card."""
        s = self.s
        by = "by tool"
        if s.ctx.asked is None and s.ctx.ambiguous_keys and not s.error:
            s.ctx.asked = card.safety_card(s.agent.ledger.state(), s.ctx.ambiguous_keys)
            by = "by code"
            if s.ctx.asked is not None:
                s.text_parts[:] = [text(s.ctx.asked, "question")]
        if s.ctx.asked is None and s.ctx.rule_asks and not s.error:
            target, conflict_id = next(iter(s.ctx.rule_asks.items()))
            state = s.agent.ledger.state()
            conflict = state.conflict(conflict_id)
            s.ctx.asked = card.rule_card(state, target, conflict) if conflict is not None else None
            by = "by code"
            if s.ctx.asked is not None:
                s.text_parts[:] = [text(s.ctx.asked, "question")]
        if s.ctx.asked is None:
            return None
        route = s.route = s.route or Route("forced")
        route.status, route.question = ASKED, text(s.ctx.asked, "question")
        route.add_note("asked the customer with choices")
        return by, text(s.ctx.asked, "ask_id")

    async def _finish(self) -> AsyncIterator[Rec]:
        """Clean the answer (blocks, internal codes), store it, close the log, and end the stream."""
        s = self.s
        if s.error:
            yield {"type": "error", "message": s.error}
        asked = self._ask_card()
        answer = "".join(s.text_parts)
        if "[[" in answer:  # block lines the interface draws from stored facts: only the bid's own facts
            answer = clean_blocks(answer, {str(f["fact_id"]) for f in s.agent.ledger.state().visible()},
                                  writeups=stored_writeups(s.agent.ledger.bid.paths), charts=stored_charts(s.agent.ledger.bid.paths),
                                  calendars=stored_calendars(s.agent.ledger.bid.paths), outlines=stored_outlines(s.agent.ledger.bid.paths),
                                  tables=stored_tables(s.agent.ledger.bid.paths))
        answer = without_raw_codes(answer)  # the customer is never shown an internal ID; the stored message is the cleaned text
        reply: Rec = {**message("assistant", answer or (s.error or ""), tools=s.steps, conflict_ids=s.ctx.conflict_ids), **s.ids}
        if s.route is not None:
            reply["planning"] = s.route.record()
        if s.ctx.asked is not None:
            reply["ask"] = s.ctx.asked
        if edits := outline_edits_of(s.ctx.outline_edits):
            reply["outline_edits"] = edits
        self._report(reply)
        try:
            s.store.append_message(reply)
        except Exception:  # the log must never break the chat
            s.tlog.write_errors += 1
        s.tlog.log("assistant_message", text=reply["text"], tools=len(s.steps), conflict_ids=reply["conflict_ids"],
                   planning=reply.get("planning"), **({"ask": asked[0]} if asked else {}), **_report_ids(reply))
        self._faults(text(reply, "text"))
        s.tlog.end(s.error)
        self.goto(S.DONE)
        yield {"type": "done", "message": reply}


async def chat(agent: Agent, user_text: str, choice: card.Choice | card.OutlineChoice | card.ConflictChoice | card.ConflictTalk | None = None,
               *, acting_as: str = "") -> AsyncIterator[Rec]:
    """Handle one customer message (a click on a card's button, when `choice` is given); yield the stream events (text, tool,
    progress, outline_build, plan, changed, conflict, error, done)."""
    async for event in Turn(agent, user_text, choice, acting_as=acting_as).events():
        yield event
