"""The services one chat of a bid works with. The entry point is `turn.chat`.

The model sits behind `ChatClient`, so tests script it and never call the API. No FastAPI import here.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from ..ledger import Checker, Ledger
from ..llm import ChatClient, LLMClient
from ..settings import Settings
from .holder import CardQueue, ModelHolder
from .plan import Planning
from .sessions import ChatStore, Conversation
from .vectors import Vectors


@dataclass
class Agent:
    """What a turn needs: the bid's ledger, the model holder, the model, how plans are approved, the consistency checker."""

    ledger: Ledger
    holder: ModelHolder
    model: ChatClient
    planning: Planning | None = None  # None: the plain tool loop, with no plan
    checker: Checker | None = None
    settings: Settings | None = None  # read from the environment at each turn when not given
    vectors: Vectors | None = None  # the search by meaning, shared by every turn; None: words only
    cards: CardQueue | None = None  # the card runner, for the tools that add or rewrite a card; None: none can be written
    reading: bool = False  # the bid's documents are being read now, for get_bid
    conversation: Conversation | None = None  # where the turn keeps its messages and log; None: the bid's chat
    offered: frozenset[str] | None = None  # the tools a headless turn offers (plus the plan's two when it plans); None: the chat's lists, unchanged
    rounds: int | None = None  # rounds of tools a headless turn may use; None: the chat's own limits (`rounds.MAX_ROUNDS`, `PLAN_ROUNDS`)

    small: Callable[[], LLMClient | None] | None = None  # the model of the company-rules check (`check_company_rules`); None: none is set

    @property
    def store(self) -> Conversation:
        return self.conversation or ChatStore(self.ledger.bid)

