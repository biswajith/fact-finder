"""What one turn of the Bids-page chat works with. The API layer builds it; nothing here reads the runs folder itself."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from ...company import RulesView
from ...ledger import Checker, Ledger
from ...llm import ChatClient
from ...settings import Settings
from ..holder import ModelHolder
from ..vectors import Vectors
from .store import HomeStore


@dataclass(frozen=True)
class HomeBid:
    """One bid as the list shows it: what `bid.manifest.list_bids` gives, without its documents' contents."""

    bid_id: str
    name: str
    customer: str
    documents: int
    facts: int


@dataclass
class HomeAgent:
    """The services a turn needs: the conversation, the model, and for each bid its ledger, model holder and whether it is being read."""

    store: HomeStore
    model: ChatClient
    ledger_of: Callable[[str], Ledger]  # a bid's ledger by ID; raises for a bid that does not exist
    holder_of: Callable[[str], ModelHolder]
    reading: Callable[[str], bool]  # the bid's documents are being read now
    all_bids: Callable[[], list[HomeBid]]  # every bid there is, for `list_bids`
    rules: Callable[[], RulesView]  # the company's rules, for `get_company_rules`
    checker: Checker | None = None
    settings: Settings | None = None  # read from the environment at each turn when not given
    vectors: Vectors | None = None  # the search by meaning, shared by every turn; None: words only
