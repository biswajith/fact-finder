"""What a document's blocks are for, shown to the reading and to the chat.

Pure code over the blocks and parts BLOCKS found for one document. A block "names the proposal's parts" when a PART line
cites one of its units: the list that says what the proposal must contain.
"""

from __future__ import annotations

from collections.abc import Collection, Sequence

from ..read import escape
from .model import Block, Part

NAMES_PARTS = "names the proposal's parts"
SEP = " · "
MARK = "== "


def names_parts(units: Collection[str], parts: Sequence[Part]) -> bool:
    """Whether a PART line cites one of these units."""
    return any(p.cite in units for p in parts)


def role_lines(blocks: Sequence[Block], parts: Sequence[Part]) -> dict[str, str]:
    """The line to show before the unit where each block starts: `== <label> · <kind>`, then ` · names the proposal's parts`
    when the block holds a unit a PART line cites."""
    out: dict[str, str] = {}
    for b in blocks:
        said = [escape(b.label), b.kind, *([NAMES_PARTS] if names_parts(b.units, parts) else [])]
        out[b.start] = MARK + SEP.join(said)
    return out


def block_of(blocks: Sequence[Block], uid: str) -> Block | None:
    """The block that holds a unit."""
    return next((b for b in blocks if uid in b.units), None)

