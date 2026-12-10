"""Shared by the chat tests: a bid of a few facts, a scripted chat model, and one call that plays a turn. No model is called."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from collections.abc import AsyncIterator, Sequence
from pathlib import Path

from ledger_kit import MORE, cite_all, make_bid

from fact_extractor.chat import Agent, Planning, chat
from fact_extractor.chat.ctx import Ctx
from fact_extractor.chat.tools import BY_NAME, parse_arguments
from fact_extractor.domain.records import Rec
from fact_extractor.ledger import Checker, Ledger
from fact_extractor.llm import ChatEvent, ChatMessage, Scripted, ToolCall
from fact_extractor.llm.scripted import ChatCall, played, tools_on
from fact_extractor.settings import DEFAULT_DECISIONS_MODEL, Settings
from fact_extractor.chat.holder import ModelHolder

NO_COMPOSE = Settings(compose_effort=None)  # a turn that writes its reply in the loop, with no compose call


class ScriptedChat(Scripted):
    """A chat model that plays one scripted turn per call: a list of text pieces and ToolCalls (or an exception to raise)."""

    def __init__(self, *turns: Sequence[ChatEvent] | Exception) -> None:
        super().__init__()
        self.turns = list(turns)

    async def stream(self, messages, tools, *, cache_key=None, allow_tools=True, effort=None) -> AsyncIterator[ChatEvent]:  # type: ignore[override,no-untyped-def]
        self.chat_calls.append(ChatCall(tuple(messages), tuple(tools), cache_key, allow_tools, effort))
        turn = self.turns.pop(0) if self.turns else ["(no more script)"]
        if isinstance(turn, Exception):
            raise turn
        on = tools_on(tools, allow_tools=allow_tools, effort=effort)
        for item in turn:
            yield played(item, on)

    @property
    def seen(self) -> list[list[ChatMessage]]:
        """The messages of every call, as plain data."""
        return [json.loads(json.dumps(list(c.messages))) for c in self.chat_calls]

    @property
    def tools(self) -> list[list[str]]:
        """The names of the tools offered on every call."""
        return [[t["function"]["name"] for t in c.tools] for c in self.chat_calls]


def call(name: str, cid: str = "call_1", **args: object) -> ToolCall:
    if name == "propose_plan":
        args.setdefault("kind", "question")  # required by the tool; a test that cares about it passes its own
    return ToolCall(cid, name, json.dumps(args))


def types(events: list[Rec]) -> list[str]:
    return [str(e["type"]) for e in events]


def make_ledger(tmp_path: Path, facts: list[Rec] | None = None, conflicts: list[Rec] | None = None,
                documents: list[Rec] | None = None) -> Ledger:
    """The ledger of a bid whose build is `facts` (MORE when not given)."""
    return Ledger(make_bid(tmp_path, MORE if facts is None else facts, conflicts, documents=documents))


UNIT = "d1:p1.1"


def with_unit(ledger: Ledger) -> Ledger:
    """A ledger that knows one source unit, `UNIT`, so a fact can be added citing it (the test bids have no documents)."""
    ledger.cite = lambda token: ({"id": "p1.1", "page": 1, "page_label": "1", "section": "S", "text": "The County seeks bids.",
                                  "doc_no": 1} if token == UNIT else None)  # type: ignore[method-assign]
    return ledger


def summaries(answer=cite_all) -> ModelHolder:  # type: ignore[no-untyped-def]
    return ModelHolder(Scripted(completions=answer))


async def run_chat(ledger: Ledger, svc: ModelHolder, model: Scripted, text: str = "hello", planning: Planning | None = None,
                   *, settings: Settings = NO_COMPOSE, checker: Checker | None = None) -> list[Rec]:
    return [e async for e in chat(Agent(ledger, svc, model, planning, checker, settings), text)]


def ctx_of(ledger: Ledger, svc: ModelHolder) -> Ctx:
    return Ctx(ledger, svc)


async def use(ctx: Ctx, name: str, **args: object) -> Rec:
    """Run one tool as the loop does, but let its failure raise: the result of the call."""
    if name == "propose_plan":
        args.setdefault("kind", "question")  # required by the tool; a test that cares about it passes its own
    return await BY_NAME[name].run(ctx, parse_arguments(json.dumps(args)))


# --- the plan: a judge that gives one verdict, and a Decisions client that answers from a script ---------------------------------

from langchain_openai.decisions import ChoiceAnswer, DecisionResponse, Usage  # noqa: E402

from fact_extractor.chat.plan import VERDICTS, Feedback  # noqa: E402
from fact_extractor.llm import OpenAIDecisionsClient  # noqa: E402


class StubJudge:
    """Always the same verdict on the customer's reply to a plan."""

    def __init__(self, verdict: str) -> None:
        self.verdict = verdict

    async def judge(self, context: str, plan: str, reply: str) -> Feedback:
        return Feedback(self.verdict, "judge")


def planning(ask: str = "never", verdict: str = "approve") -> Planning:
    """Every message gets a plan; `ask` says when it waits for a yes (never, risky or always)."""
    return Planning(StubJudge(verdict), ask)


class FakeDecisions:
    """Stands in for OpenAIDecisions: records each request, answers with a scripted answer or raises."""

    def __init__(self, *answers: ChoiceAnswer | Exception) -> None:
        self.answers = list(answers)
        self.requests: list[dict] = []  # type: ignore[type-arg]

    async def ainvoke(self, request):  # type: ignore[no-untyped-def]
        self.requests.append(request)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return DecisionResponse(model="gpt-6-luna", answers={"q": answer}, usage=Usage(input_tokens=10))


def decisions_client(fake: FakeDecisions) -> OpenAIDecisionsClient:
    return OpenAIDecisionsClient(DEFAULT_DECISIONS_MODEL, invoker=fake)


def verdict(value: str, confidence: float = 0.9) -> ChoiceAnswer:
    rest = (1 - confidence) / (len(VERDICTS) - 1)
    probs = {m: (confidence if m == value else rest) for m in VERDICTS}
    return ChoiceAnswer(type="choice", choice=value, probabilities=probs, confidence=confidence)


JSON_PLAN = '{"steps": ["Find the deadlines", "Check each against the schedule", "Answer"]}'
SHOWN = "Plan:\n1. Find the deadlines\n2. Check each against the schedule\n3. Answer"


def events_of(ledger: Ledger) -> list[Rec]:
    """The log of the current chat session."""
    from fact_extractor.chat import ChatStore

    store = ChatStore(ledger.bid)
    return store.events(store.session())


def summary_model() -> Scripted:
    """A summaries model that answers every row of every prompt, citing every fact."""
    return Scripted(completions=cite_all)


def timed_session(sid: str) -> list[Rec]:
    """The events of a session log with known seconds, for the pages that show where a chat spends its time (no model is
    called). Turn 1, "What are the key dates?": breakdown 5.2 s, search 1.3, lookups round 1 1.3, plan round 2 2.5, a
    tick-only round 1.1, compose 2.7 with its first words 0.6 s in; 14.2 s in all, the first words at 12.0 s. Turn 2,
    "And the contract term?": breakdown 1.0, compose 2.0 (first words 0.4 in), answered from the lookups; 3.5 s."""
    events: list[Rec] = []
    clock = 0.0

    def add(turn: str, event: str, took: float = 0.0, **fields: object) -> None:
        nonlocal clock
        clock += took
        at = datetime(2026, 1, 5, 10, 0, 0, tzinfo=timezone.utc) + timedelta(seconds=clock)
        seq = sum(1 for e in events if e["turn_id"] == turn) + 1
        events.append({"at": at.strftime("%Y-%m-%dT%H:%M:%SZ"), "session_id": sid, "turn_id": turn, "seq": seq, "event": event, **fields})

    def llm(turn: str, purpose: str, seconds: float, round_no: int, *tools: str, **more: object) -> None:
        add(turn, "llm_call", seconds, purpose=purpose, round=round_no, messages=2, model="m", tools_offered=1, tools_allowed=True,
            tool_calls=[{"name": t} for t in tools], text_chars=0, seconds=seconds, input_tokens=100, cached_tokens=0, output_tokens=20,
            cost_usd=0.001, **more)

    add("t1", "user_message", text="What are the key dates?")
    llm("t1", "breakdown", 5.2, 0)
    add("t1", "tool", 1.3, name="search", round=0, ok=True, summary="4 hits", seconds=1.3)
    llm("t1", "plan_explore", 1.3, 1, "search")
    llm("t1", "plan_explore", 2.5, 2, "propose_plan")
    llm("t1", "loop", 1.1, 3, "update_plan")
    llm("t1", "compose", 2.7, 4, first_token_seconds=0.6)
    add("t1", "assistant_message", text="The key dates are in the RFP.")
    add("t1", "turn_end", totals={"seconds": 14.2, "llm_calls": 5, "tool_calls": 1})
    add("t2", "user_message", text="And the contract term?")
    llm("t2", "breakdown", 1.0, 0)
    llm("t2", "compose", 2.0, 1, first_token_seconds=0.4)
    add("t2", "assistant_message", text="Three years.", planning={"note": "answered from the lookups"})
    add("t2", "turn_end", totals={"seconds": 3.5, "llm_calls": 2, "tool_calls": 0})
    return events
