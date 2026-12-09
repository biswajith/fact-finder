"""The wire models of the Overview's cards (`cards.py`)."""

from __future__ import annotations

from typing import Literal

from .wire import Wire


class CardPartView(Wire):
    """One part of the outline, as the mirror card lists it."""

    key: str
    title: str
    kind: str
    proposed: bool
    items: int


class CardOutlineView(Wire):
    """The mirror card's body, built from the bid's latest outline: `missing` when none has been made."""

    state: Literal["missing", "done", "stale"]
    outline_id: str
    made: str
    parts: list[CardPartView]


class CardView(Wire):
    """A card of the bid: its definition, and where its answer stands."""

    id: str
    title: str
    kind: Literal["system", "reader", "suggested", "chat", "pinned", "mirror"]
    version: int
    prompt: str  # what the card asks (the bid's own wording for a system card that has one); empty for the mirror card
    edited: bool  # a system card running on the bid's own prompt
    state: Literal["not written", "queued", "running", "done", "failed", "stale"]
    why_stale: list[str]
    answer: str  # the chat's markdown with its block lines
    cited: list[str]
    unchecked: list[str]  # prose lines with a figure no cited fact states
    cost: float
    written_at: str
    written_reason: str  # why the answer shown was written (after_read, by_hand, facts_changed, ...)
    reason: str  # why it is queued or running now
    conflict_id: str  # written_reason conflict_answered: the conflict whose answer (or take back) made the card be written again
    conflict_title: str  # that conflict's title when the card was queued
    error: str
    outline: CardOutlineView | None = None  # the mirror card only


class CardsView(Wire):
    cards: list[CardView]
    busy: bool  # a card is queued or running: poll again, or open the stream


class CardIn(Wire):
    title: str
    prompt: str


class CardPatch(Wire):
    title: str | None = None  # a card added to the bid only
    prompt: str | None = None  # an added card's prompt, or a system card's own wording


class CardsQueued(Wire):
    queued: list[str]  # the cards now waiting to be written (one already waiting or running is left as it is)
