"""Shared by the chat tests: a bid of a few facts, a scripted chat model, and one call that plays a turn. No model is called."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator, Sequence
from pathlib import Path

from ledger_kit import MORE, cite_all, make_bid

from fact_extractor.chat import Agent, Planning, chat
from fact_extractor.chat.ctx import Ctx
from fact_extractor.chat.tools import BY_NAME, parse_arguments
from fact_extractor.domain.records import Rec
from fact_extractor.ledger import Checker, Ledger
from fact_extractor.llm import ChatEvent, ChatMessage, Scripted, ToolCall
from fact_extractor.llm.scripted import ChatCall
from fact_extractor.settings import Settings
from fact_extractor.summaries import SummaryService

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
        for item in turn:
            yield item

    @property
    def seen(self) -> list[list[ChatMessage]]:
        """The messages of every call, as plain data."""
        return [json.loads(json.dumps(list(c.messages))) for c in self.chat_calls]

    @property
    def tools(self) -> list[list[str]]:
        """The names of the tools offered on every call."""
        return [[t["function"]["name"] for t in c.tools] for c in self.chat_calls]


def call(name: str, cid: str = "call_1", **args: object) -> ToolCall:
    return ToolCall(cid, name, json.dumps(args))


def types(events: list[Rec]) -> list[str]:
    return [str(e["type"]) for e in events]


def make_ledger(tmp_path: Path, facts: list[Rec] | None = None, conflicts: list[Rec] | None = None,
                documents: list[Rec] | None = None) -> Ledger:
    """The ledger of a bid whose build is `facts` (MORE when not given)."""
    return Ledger(make_bid(tmp_path, MORE if facts is None else facts, conflicts, documents=documents))


def summaries(answer=cite_all) -> SummaryService:  # type: ignore[no-untyped-def]
    return SummaryService(Scripted(completions=answer))


async def run_chat(ledger: Ledger, svc: SummaryService, model: Scripted, text: str = "hello", planning: Planning | None = None,
                   *, settings: Settings = NO_COMPOSE, checker: Checker | None = None) -> list[Rec]:
    return [e async for e in chat(Agent(ledger, svc, model, planning, checker, settings), text)]


def ctx_of(ledger: Ledger, svc: SummaryService) -> Ctx:
    return Ctx(ledger, svc)


async def use(ctx: Ctx, name: str, **args: object) -> Rec:
    """Run one tool as the loop does, but let its failure raise: the result of the call."""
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
        return Feedback(self.verdict, "forced")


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
    return OpenAIDecisionsClient(invoker=fake)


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


async def tool(ctx: Ctx, name: str, args: dict | None = None) -> Rec:  # type: ignore[type-arg]
    """Run one tool with arguments given as a dict, and let its failure raise."""
    return await use(ctx, name, **(args or {}))


def summary_model() -> Scripted:
    """A summaries model that answers every row of every prompt, citing every fact."""
    return Scripted(completions=cite_all)
