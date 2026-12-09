"""What the chat takes from the services around it. The service that holds the app's models: the model its write-up, table, matrix and outline tools ask, and
the word that the bid's facts or conflicts changed (so the cards that rest on them are written again). Nothing else of the service
is the chat's to reach: `SummaryService` has both, and the card service will."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Protocol

from ..bid.manifest import Bid
from ..ledger import Ledger
from ..llm import CompletionClient


class CardQueue(Protocol):
    """What the chat takes from the card runner: whether a card is waiting or being written, and the word to write cards."""

    def status(self, bid: Bid, card_id: str) -> tuple[str, str] | None: ...

    def queue(self, bid: Bid, card_ids: Iterable[str], reason: str) -> list[str]: ...


class ModelHolder(Protocol):
    @property
    def model(self) -> CompletionClient: ...

    def notify_change(self, ledger: Ledger) -> None: ...
