"""Overview card definitions: what a card is, and the twelve that ship with the app.

A card is a short markdown prompt with an ID, a title, a version, a kind and an origin. A headless chat turn writes its
answer (the runner, in `chat/`); this module holds only the definitions.

Kinds: `system` (the eight cards every bid has; their IDs are the old section keys, so stored layouts, plan sidecars,
profiles and left-off lists stay valid), `reader` (added by the reader), `suggested` (offered to the reader, not shown until
accepted), `chat` (added by the chat), `pinned` (a table or chart pinned from a chat answer) and `mirror` (never run: no
prompt, no hash, no cost; drawn by code from a stored record, as the Response outline card is).

Origin says where the card is kept: `bid` (in the bid's own file) or `library` (shared by every bid). The shipped cards are
the app's own and have origin `bid`: a bid shows them, and may override a system card's prompt and reset it
(`card_results.set_prompt`, `reset_prompt`).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from ..text.templates import load

KINDS: Final = ("system", "reader", "suggested", "chat", "pinned", "mirror")
ORIGINS: Final = ("bid", "library")
SYSTEM_IDS: Final = ("buyer", "submission", "gates", "scoring", "questions", "contract", "requirements", "dates")
OUTLINE_ID: Final = "outline"


@dataclass(frozen=True)
class CardDef:
    """One card: a prompt run by the runner, or (kind `mirror`) a record drawn by code."""

    id: str
    title: str
    version: int
    kind: str
    origin: str = "bid"
    prompt: str = ""  # the card's message to the headless turn; "" for a mirror card
    shape: str = ""  # a mirror card's record: "outline"

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ValueError(f"card {self.id}: kind {self.kind!r} is not one of {', '.join(KINDS)}")
        if self.origin not in ORIGINS:
            raise ValueError(f"card {self.id}: origin {self.origin!r} is not one of {', '.join(ORIGINS)}")
        if (self.kind == "mirror") != (not self.prompt):
            raise ValueError(f"card {self.id}: a mirror card has no prompt and every other card has one")
        if (self.kind == "mirror") != bool(self.shape):
            raise ValueError(f"card {self.id}: only a mirror card has a shape")

    @property
    def runs(self) -> bool:
        """Whether the runner writes this card (a mirror card is never run)."""
        return self.kind != "mirror"


def _shipped(card_id: str, title: str, file: str, *, kind: str) -> CardDef:
    return CardDef(card_id, title, 1, kind, prompt=load("fact_extractor.summaries", file))


SYSTEM: Final = (
    _shipped("buyer", "Buyer information", "prompts/cards/buyer.md", kind="system"),
    _shipped("submission", "Submission instructions", "prompts/cards/submission.md", kind="system"),
    _shipped("gates", "Go/no-go gates", "prompts/cards/gates.md", kind="system"),
    _shipped("scoring", "Scoring criteria", "prompts/cards/scoring.md", kind="system"),
    _shipped("questions", "Clarifications", "prompts/cards/questions.md", kind="system"),
    _shipped("contract", "Contract terms and risks", "prompts/cards/contract.md", kind="system"),
    _shipped("requirements", "Requirements", "prompts/cards/requirements.md", kind="system"),
    _shipped("dates", "Key dates", "prompts/cards/dates.md", kind="system"),
)
SUGGESTED: Final = (
    _shipped("buyer_told", "What the buyer told us", "prompts/cards/buyer_told.md", kind="suggested"),
    _shipped("competitors", "Competitors and next steps", "prompts/cards/competitors.md", kind="suggested"),
    _shipped("changed", "What changed", "prompts/cards/changed.md", kind="suggested"),
    _shipped("forms", "Forms to complete", "prompts/cards/forms.md", kind="suggested"),
)
OUTLINE: Final = CardDef(OUTLINE_ID, "Response outline", 1, "mirror", shape="outline")

SHIPPED: Final = (*SYSTEM, *SUGGESTED, OUTLINE)
BY_ID: Final = {c.id: c for c in SHIPPED}


def shipped(card_id: str) -> CardDef | None:
    """The shipped card with this ID, or None."""
    return BY_ID.get(card_id)
