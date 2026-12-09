"""What the chat takes from the services around it: the model holder (the plain-completion model its write-up, table, matrix and
outline tools ask, and the word that the bid's facts or conflicts changed, so the cards that rest on them are written again) and
the card queue. Nothing else of the services is the chat's to reach."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Protocol

from ..bid.manifest import Bid
from ..ledger import Ledger
from ..llm import CallLog, CompletionClient, providers
from ..settings import Settings


class CardQueue(Protocol):
    """What the chat takes from the card runner: whether a card is waiting or being written, and the word to write cards."""

    def status(self, bid: Bid, card_id: str) -> tuple[str, str] | None: ...

    def queue(self, bid: Bid, card_ids: Iterable[str], reason: str) -> list[str]: ...


class ModelHolder:
    """The model of the app's plain completions, with the call log its cost is read from. `on_change` is told when facts or
    conflicts change: the card runner (`chat/card_runner.py`) is set there by the services."""

    def __init__(self, model: CompletionClient | None = None, *, log: CallLog | None = None, settings: Settings | None = None) -> None:
        self.log = log if log is not None else CallLog()
        self.model: CompletionClient = model or providers.completion(settings or Settings.load(), log=self.log)
        self.on_change: Callable[[Ledger], None] | None = None

    def notify_change(self, ledger: Ledger) -> None:
        """Facts or conflicts changed: tell the card runner."""
        if self.on_change is not None:
            self.on_change(ledger)
