"""Shared by the card tests: a scripted chat model that writes a card, a runner over a bid's ledger, and what a run left behind.
No model is called."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

from chatkit import NO_COMPOSE, ScriptedChat

from fact_extractor.chat import Agent
from fact_extractor.chat.card_runner import CardRunner
from fact_extractor.ledger import Ledger
from fact_extractor.llm import ChatEvent, Scripted
from fact_extractor.llm.scripted import ChatCall
from fact_extractor.summaries import SummaryService

PLAN = '{"steps": ["Look the facts up"], "findings": "", "changes": []}'
ANSWER = "The buyer is the County [f_b1]."


class CardChat(ScriptedChat):
    """Plays every card turn: the planner's call gets a plan, the writing call the card's answer (`answers` by the card's prompt, else
    `ANSWER`). `plan_gates` and `answer_gates` hold the call of a card (by its prompt) until the test sets the event."""

    def __init__(self, answers: dict[str, str] | None = None) -> None:
        super().__init__()
        self.answers = answers or {}
        self.plan_gates: dict[str, asyncio.Event] = {}
        self.answer_gates: dict[str, asyncio.Event] = {}
        self.planned: list[str] = []  # the prompts of the cards whose planning call started, in order
        self.written: list[str] = []  # the prompts whose writing call started
        self.hold: asyncio.Event | None = None  # every writing call waits for this one
        self.active = self.most_active = 0

    async def stream(self, messages, tools, **kw) -> AsyncIterator[ChatEvent]:  # type: ignore[no-untyped-def,override]
        self.chat_calls.append(ChatCall(tuple(messages), tuple(tools), kw.get("cache_key"), kw.get("allow_tools", True), kw.get("effort")))
        prompt = str(next(m["content"] for m in messages if m["role"] == "user"))
        last = messages[-1]
        self.active += 1
        self.most_active = max(self.most_active, self.active)
        try:
            if last["role"] == "system" and str(last["content"]).startswith("Before you change anything"):
                self.planned.append(prompt)
                if prompt in self.plan_gates:
                    await self.plan_gates[prompt].wait()
                yield PLAN
            else:
                self.written.append(prompt)
                if self.hold is not None:
                    await self.hold.wait()
                if prompt in self.answer_gates:
                    await self.answer_gates[prompt].wait()
                answer = self.answers.get(prompt, ANSWER)
                yield answer
        finally:
            self.active -= 1


def agent_of(model: Scripted):  # type: ignore[no-untyped-def]
    """The services of a card turn over a ledger, with `model` as the chat."""
    return lambda ledger: Agent(ledger, SummaryService(Scripted()), model, settings=NO_COMPOSE)


def runner_over(ledger: Ledger, model: Scripted, **kw: float) -> CardRunner:
    return CardRunner(lambda bid: ledger, agent_of(model), **kw)  # type: ignore[arg-type]
