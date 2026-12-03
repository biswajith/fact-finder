"""How one bid's Overview is laid out: its cards in order, each half or full width, and the cards hidden.

The layout is a view preference, so it lives in its own file beside the manifest (`overview.json`) and never rebuilds
anything. A bid without the file gets the default. A card added to the app later is not in any saved layout: it is shown
at the end, so a new card is never hidden without the reader choosing to hide it. A saved key the app no longer has is
dropped when read.

The bid's widgets (`widgets.py`) are cards too, named by their IDs: the caller passes the ones the bid shows (`widgets`).
A widget added to the bid comes at the end, half width; one taken off is dropped. A bid with no widget reads as before.
"""

from __future__ import annotations

from collections.abc import Sequence

from ..domain.records import Rec
from ..domain.types import Json
from ..ledger import BadRequest
from ..store.fs import read_json_or, write_json
from ..store.layout import BidPaths

TILES = "tiles"  # the four count tiles are a card like the others
CARDS: tuple[str, ...] = (TILES, "dates", "submission", "gates", "buyer", "scoring", "contract", "requirements", "questions")
WIDTHS = ("half", "full")
FULL_BY_DEFAULT = (TILES, "dates")


def _card(key: str) -> Rec:
    return {"key": key, "width": "full" if key in FULL_BY_DEFAULT else "half"}


def default(widgets: Sequence[str] = ()) -> Rec:
    return {"cards": [_card(k) for k in (*CARDS, *widgets)], "hidden": [], "saved": False}


def _settled(cards: Sequence[Rec], hidden: Sequence[str], known: Sequence[str]) -> Rec:
    """Known cards only, each once; a card in neither list goes at the end."""
    seen: set[str] = set()
    shown: list[Json] = []
    for c in cards:
        key, width = str(c.get("key", "")), c.get("width")
        if key in known and key not in seen:
            seen.add(key)
            shown.append({"key": key, "width": width if width in WIDTHS else _card(key)["width"]})
    gone = [k for k in dict.fromkeys(hidden) if k in known and k not in seen]
    seen |= set(gone)
    shown += [_card(k) for k in known if k not in seen]
    hidden_out: list[Json] = [*gone]
    return {"cards": shown, "hidden": hidden_out}


def read(paths: BidPaths, widgets: Sequence[str] = ()) -> Rec:
    raw = read_json_or(paths.overview, None)
    if not isinstance(raw, dict):
        return default(widgets)
    saved_cards, saved_hidden = raw.get("cards"), raw.get("hidden")
    cards = [c for c in saved_cards if isinstance(c, dict)] if isinstance(saved_cards, list) else []
    hidden = [h for h in saved_hidden if isinstance(h, str)] if isinstance(saved_hidden, list) else []
    return {**_settled(cards, hidden, (*CARDS, *widgets)), "saved": True}


def check(cards: Sequence[Rec], hidden: Sequence[str], widgets: Sequence[str] = ()) -> None:
    """A layout sent by the page must name known cards, each once, either shown or hidden."""
    keys = [str(c["key"]) for c in cards] + list(hidden)
    unknown = [k for k in keys if k not in CARDS and k not in widgets]
    if unknown:
        raise BadRequest(f"unknown card {unknown[0]}; cards: {', '.join((*CARDS, *widgets))}")
    twice = [k for k in keys if keys.count(k) > 1]
    if twice:
        raise BadRequest(f"card {twice[0]} is named twice")
    bad = [c for c in cards if c["width"] not in WIDTHS]
    if bad:
        raise BadRequest(f"width must be one of {', '.join(WIDTHS)}")


def save(paths: BidPaths, cards: Sequence[Rec], hidden: Sequence[str], *, widgets: Sequence[str] = ()) -> Rec:
    check(cards, hidden, widgets)
    settled = _settled(cards, hidden, (*CARDS, *widgets))
    write_json(paths.overview, settled)
    return {**settled, "saved": True}


def reset(paths: BidPaths, widgets: Sequence[str] = ()) -> Rec:
    paths.overview.unlink(missing_ok=True)
    return default(widgets)
