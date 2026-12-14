"""What one message to the Bids-page chat knows as it goes."""

from __future__ import annotations

from dataclasses import dataclass, field

from ...domain.records import Rec
from ..log import TurnLog
from .agent import HomeAgent


@dataclass
class HomeTurn:
    agent: HomeAgent
    tlog: TurnLog
    text: str  # the user's message
    context: list[str]  # the bids it is about
    history: list[dict[str, str]]  # what the model is sent of the earlier turns with the same bids
    key: str  # the prompt cache key of every call of the turn
    effort: str | None  # the reasoning effort of the answer's call; None: none
    ids: Rec = field(default_factory=dict)  # the session and turn IDs every stored message carries
    said: list[str] = field(default_factory=list)  # what the user was shown of the answer
    steps: list[Rec] = field(default_factory=list)  # the tool runs, as the reply keeps them
    seen: dict[str, set[str]] = field(default_factory=dict)  # the facts the answer may cite, by bid
    outputs: dict[str, dict[str, set[str]]] = field(default_factory=dict)  # the outputs the answer may show, by bid and kind
    error: str = ""
    acting_as: str = ""  # the role the user picked under "Acting as"; "" when none
