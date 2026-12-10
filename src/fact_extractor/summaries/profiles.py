"""Who reads the Overview: the order each role wants its cards in (docs/DECISIONS.md 10.11).

A profile is a list of card names: a built-in section key, or the kind of a card planned from a document type
(`planner.py`). A card in no list (a card added to the bid) goes after the others, in the order it was given. The bid manager is
the default reader.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from ..ledger import BadRequest

BID_MANAGER, BID_WRITER = "bid_manager", "bid_writer"
DEFAULT_ROLE = BID_MANAGER
ORDERS: dict[str, tuple[str, ...]] = {
    BID_MANAGER: ("gates", "submission", "dates", "changed", "buyer_told", "competitors", "contract", "scoring", "forms",
                  "requirements", "questions", "buyer"),
    BID_WRITER: ("requirements", "buyer", "buyer_told", "scoring", "contract", "gates", "submission", "dates", "forms",
                 "competitors", "changed", "questions"),
}
ROLES = tuple(ORDERS)


def checked_role(role: str) -> str:
    if role not in ORDERS:
        raise BadRequest(f"the role must be one of {', '.join(ROLES)}")
    return role


def ordered(role: str, names: Mapping[str, str]) -> list[str]:
    """The card keys of `names` (card key -> its profile name) in the role's order; the cards the profile does not name
    keep their given order, after the others."""
    order = ORDERS[checked_role(role)]
    rank = {n: i for i, n in enumerate(order)}
    return sorted(names, key=lambda k: rank.get(names[k], len(order)))  # sorted is stable


def deal(keys: Sequence[str]) -> list[list[str]]:
    """The cards, in reading order, dealt one by one into the two columns: first left, second right, third left."""
    return [list(keys[0::2]), list(keys[1::2])]
