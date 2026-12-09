"""What one turn knows as it goes: the messages sent to the model, the plan, what was said, the tools run and any error."""

from __future__ import annotations

from dataclasses import dataclass, field

from ..domain.records import Rec
from ..llm import ChatMessage
from .agent import Agent
from .ctx import Ctx
from .log import TurnLog
from .plan import Route
from .sessions import Conversation


@dataclass
class TurnState:
    agent: Agent
    store: Conversation
    tlog: TurnLog
    ctx: Ctx
    user_text: str
    history: list[dict[str, str]]  # what the model is sent of the conversation so far
    state_text: str  # the "Current state" message
    cache_key: str
    ids: Rec  # the session and turn IDs every stored message carries
    messages: list[ChatMessage]  # what the model is sent: the prefix, the history, the state, the message, then the turn's own
    effort: str | None  # the reasoning effort of the compose call; None when there is no compose step
    pending: Route | None = None  # the plan that waited for this message
    asked: Route | None = None  # the question the chat put to the customer, which this message answers
    route: Route | None = None
    text_parts: list[str] = field(default_factory=list)  # what the customer was shown (and the reply that is stored)
    steps: list[Rec] = field(default_factory=list)  # the tool runs, as the reply keeps them
    error: str | None = None
    waiting: bool = False  # the plan was proposed again and must wait for the customer's yes
    explored: list[ChatMessage] = field(default_factory=list)  # the conversation with the lookups made while planning
    composed: bool = False  # the compose call gave the reply (rounds._answer, turn._show)
    answer_now: bool = False  # the plan is answered from its lookups, with no loop (fastpath.answers_now)

    @property
    def stopped(self) -> bool:
        """The loop stops here: the plan waits for a yes, compose has written the reply, or the chat asked with a card."""
        return self.waiting or self.composed or self.ctx.asked is not None

    def say(self, text: str) -> Rec:
        """Show `text` to the customer, and keep it for the reply."""
        self.text_parts.append(text)
        return {"type": "text", "delta": text}

    def plan_event(self) -> Rec:
        """The `plan` event of the route as it stands, logged too."""
        assert self.route is not None
        rec = self.route.record()
        self.tlog.log("plan", **rec)
        return {"type": "plan", **rec}
