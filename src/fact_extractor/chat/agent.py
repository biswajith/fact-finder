"""The services one chat of a bid works with. The entry point is `turn.chat`.

The model sits behind `ChatClient`, so tests script it and never call the API. No FastAPI import here.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..ledger import Checker, Ledger
from ..llm import ChatClient
from ..settings import Settings
from ..summaries import SummaryService
from ..summaries.widget_service import WidgetService
from .plan import Planning
from .sessions import ChatStore
from .vectors import Vectors


@dataclass
class Agent:
    """What a turn needs: the bid's ledger and summaries, the model, how plans are approved, the consistency checker."""

    ledger: Ledger
    summaries: SummaryService
    model: ChatClient
    planning: Planning | None = None  # None: the plain tool loop, with no plan
    checker: Checker | None = None
    settings: Settings | None = None  # read from the environment at each turn when not given
    vectors: Vectors | None = None  # the search by meaning, shared by every turn; None: words only
    widgets: WidgetService | None = None  # writes the Overview's widgets, for the tools that add a card; None: none can be added
    reading: bool = False  # the bid's documents are being read now, for get_bid

    @property
    def store(self) -> ChatStore:
        return ChatStore(self.ledger.bid)

