"""What one turn of the Bids-page chat works with. The API layer builds it; nothing here reads the runs folder itself."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from ...ledger import Checker, Ledger
from ...llm import ChatClient
from ...settings import Settings
from ...summaries import SummaryService
from ..vectors import Vectors
from .store import HomeStore


@dataclass(frozen=True)
class HomeBid:
    """One bid as the list shows it: what `bid.manifest.list_bids` gives, without its documents' contents."""

    bid_id: str
    name: str
    customer: str
    due: str | None  # as the manifest keeps it (YYYY-MM-DD, or a longer time)
    documents: int
    facts: int


@dataclass
class HomeAgent:
    """The services a turn needs: the conversation, the model, and for each bid its ledger, summaries and whether it is being read."""

    store: HomeStore
    model: ChatClient
    ledger_of: Callable[[str], Ledger]  # a bid's ledger by ID; raises for a bid that does not exist
    summaries_of: Callable[[str], SummaryService]
    reading: Callable[[str], bool]  # the bid's documents are being read now
    all_bids: Callable[[], list[HomeBid]]  # every bid there is, for `list_bids`
    checker: Checker | None = None
    settings: Settings | None = None  # read from the environment at each turn when not given
    vectors: Vectors | None = None  # the search by meaning, shared by every turn; None: words only
