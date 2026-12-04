"""How one bid's Overview is laid out: its cards in two columns, each in order, and the cards hidden.

The layout is a view preference, so it lives in its own file beside the manifest (`overview.json`) and never rebuilds
anything. A bid without the file gets the default. A card added to the app later is not in any saved layout: it is shown
at the foot of the column with fewer cards, so a new card is never hidden without the reader choosing to hide it. A saved
key the app no longer has is dropped when read. The counts are not a card: they always stand above the columns.

The bid's widgets (`widgets.py`) are cards too, named by their IDs: the caller passes the ones the bid shows (`widgets`).
A widget added to the bid goes at the foot of the column with fewer cards; one taken off is dropped.

A layout saved before the columns (one list of cards, each half or full width) is read by dealing its cards, in order,
into the column with fewer cards; the widths are dropped.
"""

from __future__ import annotations

from collections.abc import Sequence

from ..domain.records import Rec
from ..domain.types import Json
from ..ledger import BadRequest
from ..store.fs import read_json_or, write_json
from ..store.layout import BidPaths

LEFT: tuple[str, ...] = ("dates", "gates", "buyer", "scoring")
RIGHT: tuple[str, ...] = ("submission", "requirements", "contract", "questions")
CARDS: tuple[str, ...] = (*LEFT, *RIGHT)


def _place(columns: list[list[str]], keys: Sequence[str]) -> None:
    """Each key at the foot of the column with fewer cards (the left one on a tie)."""
    for k in keys:
        min(columns, key=len).append(k)


def default(widgets: Sequence[str] = ()) -> Rec:
    columns = [list(LEFT), list(RIGHT)]
    _place(columns, widgets)
    out: list[Json] = [list(c) for c in columns]
    return {"columns": out, "hidden": [], "saved": False}


def _settled(columns: Sequence[Sequence[str]], hidden: Sequence[str], known: Sequence[str]) -> Rec:
    """Known cards only, each once; a card in neither the columns nor the hidden list goes where there is room."""
    seen: set[str] = set()
    out: list[list[str]] = [[], []]
    for i, col in enumerate(columns[:2]):
        for key in col:
            if key in known and key not in seen:
                seen.add(key)
                out[i].append(key)
    gone = [k for k in dict.fromkeys(hidden) if k in known and k not in seen]
    seen |= set(gone)
    _place(out, [k for k in known if k not in seen])
    columns_out: list[Json] = [list(c) for c in out]
    hidden_out: list[Json] = [*gone]
    return {"columns": columns_out, "hidden": hidden_out}


def _from_cards(cards: Sequence[object], known: Sequence[str]) -> list[list[str]]:
    """A layout saved as one list of cards: its known cards dealt into the two columns in its order."""
    columns: list[list[str]] = [[], []]
    keys = [str(c.get("key", "")) for c in cards if isinstance(c, dict)]
    _place(columns, [k for k in dict.fromkeys(keys) if k in known])
    return columns


def read(paths: BidPaths, widgets: Sequence[str] = ()) -> Rec:
    raw = read_json_or(paths.overview, None)
    if not isinstance(raw, dict):
        return default(widgets)
    saved_cols, saved_cards, saved_hidden = raw.get("columns"), raw.get("cards"), raw.get("hidden")
    known = (*CARDS, *widgets)
    if isinstance(saved_cols, list):
        columns = [[k for k in c if isinstance(k, str)] if isinstance(c, list) else [] for c in saved_cols]
    else:
        columns = _from_cards(saved_cards if isinstance(saved_cards, list) else [], known)
    hidden = [h for h in saved_hidden if isinstance(h, str)] if isinstance(saved_hidden, list) else []
    return {**_settled(columns, hidden, known), "saved": True}


def check(columns: Sequence[Sequence[str]], hidden: Sequence[str], widgets: Sequence[str] = ()) -> None:
    """A layout sent by the page has two columns and names known cards, each once, either in a column or hidden."""
    if len(columns) != 2:
        raise BadRequest("the layout has two columns")
    keys = [k for c in columns for k in c] + list(hidden)
    unknown = [k for k in keys if k not in CARDS and k not in widgets]
    if unknown:
        raise BadRequest(f"unknown card {unknown[0]}; cards: {', '.join((*CARDS, *widgets))}")
    twice = [k for k in keys if keys.count(k) > 1]
    if twice:
        raise BadRequest(f"card {twice[0]} is named twice")


def save(paths: BidPaths, columns: Sequence[Sequence[str]], hidden: Sequence[str], *, widgets: Sequence[str] = ()) -> Rec:
    check(columns, hidden, widgets)
    settled = _settled(columns, hidden, (*CARDS, *widgets))
    write_json(paths.overview, settled)
    return {**settled, "saved": True}


def reset(paths: BidPaths, widgets: Sequence[str] = ()) -> Rec:
    paths.overview.unlink(missing_ok=True)
    return default(widgets)
