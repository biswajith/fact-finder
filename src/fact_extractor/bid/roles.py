"""What each part of a buyer's document is for, as the reading of the document receives it.

The step that finds it (BLOCKS, `matrix/`) sits above the reading in the layers, so the reading is handed a reader of it
(`Options.purposes`) and knows only this: the line to show before the unit where each block starts, and how to keep the
answer for the stored result once that exists.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass

from ..domain.units import Tagged
from .manifest import Bid, BidDocument


@dataclass(frozen=True)
class Roles:
    """The purposes of one document's blocks: `lines` by the unit each block starts at (`== <label> · <kind>`), `keep` stores
    the answer for the result with the ID it is given, `summary` says what was found."""

    lines: Mapping[str, str]
    keep: Callable[[str], None]
    summary: str = ""


# Asks what each block of a document is for; raises when the call fails (the reading goes on without purposes).
PurposeReader = Callable[[Bid, BidDocument, Tagged], Awaitable[Roles]]
