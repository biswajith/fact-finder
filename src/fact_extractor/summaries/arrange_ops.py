"""The changes the chat and the page make to a bid's Overview: hide, show, move, add a card or the outline card, and change or reset
a card's question (`edit_prompt`, `reset_prompt`: the record also has `prompt: {before, after}`, "" for the shipped one; undo puts the
earlier wording back when the card still has the wording the change gave it, else `Conflict`; the changed answer goes stale and is written again).

Each returns a record of what it did, `{what, card, title, widget_id, before: {col, at}, after: {col, at}}`, which the ledger
keeps as an entry (`what` is hide, show, move or add; a hidden or absent card has `col` and `at` null).
The page saving a whole layout (Move up/down, Hide, Customize's Done) is one `arrange` record with `layout: {before, after}` and
`how` (`arranged()`); undo puts the before-layout back when the stored one is still the after-layout, else `Conflict`.
`undo(record)` applies the inverse to the layout as it is now: a hide is shown, a show hidden, an added card taken off, a
move put back, but only when the card is still where the move put it (else `Conflict`, which the API answers with 409).

The reading of the two columns is `layout.py`'s: it saves the file. A card is named by its key.
Where the assistant laid out the Overview (`arrangement.py`), Gates, Submission and Key dates may not be hidden, and every
operation marks the Overview as arranged by the reader, so the planner only suggests from then on. A bid with no sidecar
keeps today's freedom.
"""

from __future__ import annotations

from collections.abc import Sequence

from ..bid.manifest import Bid
from ..domain.records import Rec, items, number, strs, sub, text
from ..ledger import BadRequest, Conflict, NotFound
from . import arrangement, card_results
from .card_defs import OUTLINE_ID, SYSTEM_IDS, CardDef
from . import layout as L
from . import widgets as w

POSITIONS = ("first", "last", "before", "after")


# --- the layout as lists -----------------------------------------------------------------------------------


def _read(bid: Bid) -> tuple[list[list[str]], list[str]]:
    now = L.read(bid.paths, w.card_ids(bid))
    return [strs({"c": c}, "c") for c in items(now, "columns")], strs(now, "hidden")


def _commit(bid: Bid, columns: Sequence[Sequence[str]], hidden: Sequence[str], *, by_reader: bool = True) -> None:
    L.save(bid.paths, columns, hidden, widgets=w.card_ids(bid))
    if by_reader:
        arrangement.mark_arranged(bid)


def _where(columns: Sequence[Sequence[str]], card: str) -> Rec:
    for col, keys in enumerate(columns):
        if card in keys:
            return {"col": col, "at": list(keys).index(card)}
    return {"col": None, "at": None}


def _title(bid: Bid, card: str) -> str:
    added = card_results.card_of(bid, card)
    return added.title if added is not None else card


def _known(bid: Bid, card: str) -> None:
    if card not in L.CARDS and card not in w.card_ids(bid):
        raise BadRequest(f"unknown card {card}; cards: {', '.join((*L.CARDS, *w.card_ids(bid)))}")


def _record(bid: Bid, what: str, card: str, *, before: Rec, after: Rec) -> Rec:
    return {"what": what, "card": card, "title": _title(bid, card), "widget_id": card if card in w.card_ids(bid) else "",
            "before": before, "after": after}


def _put(columns: list[list[str]], card: str, spot: tuple[int, int]) -> None:
    columns[spot[0]].insert(min(spot[1], len(columns[spot[0]])), card)


def _foot(columns: list[list[str]], card: str) -> None:
    """At the foot of the column with fewer cards (the left one on a tie), as the layout places a new card."""
    min(columns, key=len).append(card)


def _off(columns: list[list[str]], card: str) -> None:
    for keys in columns:
        if card in keys:
            keys.remove(card)


# --- hide, show, move --------------------------------------------------------------------------------------


def _hidden(bid: Bid, card: str) -> Rec:
    """Take a card out of the columns (nothing to do when it is hidden already)."""
    columns, hidden = _read(bid)
    before = _where(columns, card)
    _off(columns, card)
    _commit(bid, columns, [*hidden, card] if card not in hidden else hidden)
    return _record(bid, "hide", card, before=before, after={"col": None, "at": None})


def hide(bid: Bid, card: str) -> Rec:
    with bid.lock:
        _known(bid, card)
        if card in arrangement.locked(bid):
            raise BadRequest(f"{_title(bid, card)} is always shown on an Overview the assistant laid out: "
                             "show the standard Overview if you need it hidden")
        return _hidden(bid, card)


def _shown(bid: Bid, card: str, *, at: Rec | None = None, by_reader: bool = True) -> Rec:
    columns, hidden = _read(bid)
    before = _where(columns, card)
    if before["col"] is None:
        _off(columns, card)
        if at and isinstance(at.get("col"), int) and isinstance(at.get("at"), int):
            _put(columns, card, (number(at, "col"), number(at, "at")))
        else:
            _foot(columns, card)
    _commit(bid, columns, [k for k in hidden if k != card], by_reader=by_reader)
    return _record(bid, "show", card, before=before, after=_where(_read(bid)[0], card))


def show(bid: Bid, card: str, *, by_reader: bool = True) -> Rec:
    """Show a card. `by_reader` False is the reader accepting the assistant's suggestion: that is not arranging by hand
    (DECISIONS 10.11), so the role stays free."""
    with bid.lock:
        _known(bid, card)
        return _shown(bid, card, by_reader=by_reader)


def _target(columns: list[list[str]], position: str, relative_to: str) -> tuple[int, int]:
    """Where a card, already taken out of `columns`, goes."""
    if position == "first":
        return 0, 0
    if position == "last":
        return (1, len(columns[1])) if len(columns[1]) <= len(columns[0]) else (0, len(columns[0]))
    near = _where(columns, relative_to)
    if not isinstance(near["col"], int) or not isinstance(near["at"], int):
        raise BadRequest(f"cannot move it {position} {relative_to or 'a card'}: that card is not shown")
    return near["col"], near["at"] + (1 if position == "after" else 0)


def move(bid: Bid, card: str, position: str, *, relative_to: str = "") -> Rec:
    """Move a shown card: `first` (top of the left column), `last` (foot of the shorter column, the right on a tie), or
    `before` or `after` the shown card `relative_to`."""
    if position not in POSITIONS:
        raise BadRequest(f"position must be one of {', '.join(POSITIONS)}")
    with bid.lock:
        _known(bid, card)
        columns, hidden = _read(bid)
        before = _where(columns, card)
        if before["col"] is None:
            raise BadRequest(f"{_title(bid, card)} is hidden: show it first")
        if position in ("before", "after") and (not relative_to or relative_to == card):
            raise BadRequest(f"say which other card to move it {position}")
        _off(columns, card)
        _put(columns, card, _target(columns, position, relative_to))
        after = _where(columns, card)
        if after == before:
            raise BadRequest(f"{_title(bid, card)} is already there")
        _commit(bid, columns, hidden)
        return _record(bid, "move", card, before=before, after=after)


# --- the page saves a whole layout ---------------------------------------------------------------------------


def _reading(columns: Sequence[Sequence[str]], hidden: Sequence[str]) -> list[str]:
    """The shown cards as they read down one column: row by row across the two columns (`arrangement.reading_order`, the page's)."""
    return [c[i] for i in range(max(map(len, columns), default=0)) for c in columns if i < len(c) and c[i] not in hidden]


def _lists(layout: Rec) -> tuple[list[list[str]], list[str]]:
    return [strs({"c": c}, "c") for c in items(layout, "columns")], strs(layout, "hidden")


def _how(before: Rec, after: Rec) -> tuple[str, str]:
    """(how, card) of the page's change of a layout, from the two layouts: one card `hidden`, `shown` again, or moved `up` / `down`
    in the reading order; two neighbours that changed places are `swapped` (named: the one first before; the page's Move up and
    Move down both make one, so which button was pressed is not known); else `arranged` of no card in particular."""
    (cols0, hid0), (cols1, hid1) = _lists(before), _lists(after)
    off, on = [k for k in hid1 if k not in hid0], [k for k in hid0 if k not in hid1]
    read0, read1 = _reading(cols0, hid0), _reading(cols1, hid1)
    if len(off) == 1 and not on and [k for k in read0 if k != off[0]] == read1:
        return "hidden", off[0]
    if len(on) == 1 and not off and [k for k in read1 if k != on[0]] == read0:
        return "shown", on[0]
    if not off and not on and read0 != read1 and sorted(read0) == sorted(read1):
        moved = [(read1.index(k) - read0.index(k), k) for k in read0
                 if [x for x in read0 if x != k] == [x for x in read1 if x != k]]
        if len(moved) == 2 and all(abs(by) == 1 for by, _ in moved):
            return "swapped", moved[0][1]
        if moved:
            by, card = max(moved, key=lambda m: abs(m[0]))
            return ("up" if by < 0 else "down"), card
    return "arranged", ""


def arranged(bid: Bid, before: Rec, after: Rec) -> Rec | None:
    """The record of the page saving a layout other than the stored one (`before`, `after`: `{columns, hidden}`), or None when
    nothing differs. `how` is `up`, `down`, `swapped`, `hidden`, `shown` or `arranged`; undo puts `layout.before` back when the layout is
    still `layout.after`."""
    was, now = _lists(before), _lists(after)
    if was == now:
        return None
    how, card = _how(before, after)
    title = _title(bid, card) if card else "Layout"
    if how == "swapped":
        read0 = _reading(*was)
        title = f"{title} and {_title(bid, read0[read0.index(card) + 1])}"
    keep: Rec = {k: {"columns": [list(c) for c in cols], "hidden": list(hid)} for k, (cols, hid) in (("before", was), ("after", now))}
    return {"what": "arrange", "how": how, "card": card or "layout", "title": title,
            "widget_id": "", "before": NO_SPOT, "after": NO_SPOT, "layout": keep}


def _unarranged(bid: Bid, record: Rec) -> Rec:
    lay = sub(record, "layout")
    was, now = sub(lay, "before"), sub(lay, "after")
    if _read(bid) != _lists(now):
        raise Conflict("the Overview's layout was changed since, so this change cannot be undone")
    columns, hidden = _lists(was)
    _commit(bid, columns, hidden)
    return {**record, "how": "arranged", "card": "layout", "title": "Layout", "layout": {"before": now, "after": was}}


# --- adding ------------------------------------------------------------------------------------------------


def add_card(bid: Bid, title: str, prompt: str, *, card_id: str = "", kind: str = "suggested", by_reader: bool = False) -> Rec:
    """Add a card (a title and a prompt, `card_results.add_card`) at the foot of the shorter column. `card_id` and the default kind are
    an accepted suggestion, which does not lock the role; the chat's own card has no ID yet (one is made) and arranges by the reader.
    The caller queues writing it."""
    with bid.lock:
        card = card_results.add_card(bid, title, prompt, kind=kind, card_id=card_id)
        columns, hidden = _read(bid)
        _commit(bid, columns, hidden, by_reader=by_reader)
        return _record(bid, "add", card.id, before={"col": None, "at": None}, after=_where(_read(bid)[0], card.id))


def add_outline(bid: Bid) -> Rec:
    """Put the Response outline card (`card_results.add_outline`) at the foot of the shorter column. Undo takes it off again."""
    with bid.lock:
        card_results.add_outline(bid)
        columns, hidden = _read(bid)
        _commit(bid, columns, hidden)
        return _record(bid, "add", OUTLINE_ID, before={"col": None, "at": None},
                       after=_where(_read(bid)[0], OUTLINE_ID))


# --- a card's question ---------------------------------------------------------------------------------------

NO_SPOT: Rec = {"col": None, "at": None}


def _prompt_record(bid: Bid, what: str, card: str, *, wording: tuple[str, str]) -> Rec:
    """The record of a change of wording: `wording` is (before, after), "" for the shipped one."""
    return {**_record(bid, what, card, before=NO_SPOT, after=NO_SPOT), "prompt": {"before": wording[0], "after": wording[1]}}


def _own_prompt(bid: Bid, card: str) -> str:
    """The wording the card runs on when the bid changed it: a system card's override ("" when it runs on the shipped one), an
    added card's own prompt."""
    if card in SYSTEM_IDS:
        return card_results.prompt_override(bid, card)
    found = card_results.card_of(bid, card)
    return found.prompt if found is not None else ""


def _runs(bid: Bid, card: str) -> CardDef:
    found = card_results.card_of(bid, card)
    if found is None:
        raise NotFound(f"no card {card}; use an id get_overview gives")
    if not found.runs:
        raise BadRequest(f"{found.title} is drawn from the bid's latest outline and has no question to change")
    return found


def _set_own_prompt(bid: Bid, card: str, prompt: str) -> None:
    """Put a card's own wording back: "" is the shipped one of a system card."""
    if card not in SYSTEM_IDS:
        card_results.edit_card(bid, card, prompt=prompt)
    elif prompt:
        card_results.set_prompt(bid, card, prompt)
    else:
        card_results.reset_prompt(bid, card)


def edit_prompt(bid: Bid, card: str, prompt: str) -> Rec:
    """Change the question a card is written from (a system card keeps its title and runs on the bid's own wording; an added card's
    prompt is replaced). The caller queues writing it again. Refused when it is the wording the card runs on already."""
    with bid.lock:
        found = _runs(bid, card)
        if prompt.strip() == found.prompt:
            raise BadRequest(f"{found.title} already has this question: nothing was changed")
        before = _own_prompt(bid, card)
        _set_own_prompt(bid, card, prompt)
        return _prompt_record(bid, "edit_prompt", card, wording=(before, prompt.strip()))


def _flat(words: str) -> str:
    return " ".join(words.split()).casefold()


def add_point(bid: Bid, card: str, point: str) -> Rec:
    """Add one point to a card's prompt as it is now, on a new paragraph (`Also cover: <point>.`), and save it as `edit_prompt` does
    (the same record, so the same Undo). Refused when an earlier added point is the same or the result is too long. Only added points
    are compared: a word of the point that the prompt's own wording also uses (a short point is often one) is not the same point."""
    with bid.lock:
        found = _runs(bid, card)
        line = " ".join(point.split())
        if not line:
            raise BadRequest("point is empty: send what the card should also cover")
        added = {_flat(row.removeprefix("Also cover:")).rstrip(".") for row in found.prompt.splitlines() if row.startswith("Also cover:")}
        if _flat(line).rstrip(".") in added:
            raise BadRequest(f"{found.title}'s prompt already has this point: nothing was changed")
        prompt = f"{found.prompt.rstrip()}\n\nAlso cover: {line}{'' if line.endswith('.') else '.'}"
        if len(prompt) > card_results.MAX_PROMPT:
            raise BadRequest(f"with this point {found.title}'s prompt would be {len(prompt)} characters; the most is {card_results.MAX_PROMPT}. "
                             "Send a shorter point, or reword the card with edit_card, shortening its prompt")
        return edit_prompt(bid, card, prompt)


def reset_prompt(bid: Bid, card: str) -> Rec:
    """Take a system card back to its shipped question. Refused for a card with no wording of its own. The caller queues writing it."""
    with bid.lock:
        found = _runs(bid, card)
        if card not in SYSTEM_IDS:
            raise BadRequest(f"only a system card ({', '.join(SYSTEM_IDS)}) has a shipped question to go back to; {card!r} is not one")
        had = card_results.prompt_override(bid, card)
        if not had:
            raise BadRequest(f"{found.title} already runs on its shipped question: there is nothing to reset")
        card_results.reset_prompt(bid, card)
        return _prompt_record(bid, "reset_prompt", card, wording=(had, ""))


def _prompt_undone(bid: Bid, record: Rec) -> Rec:
    card, what, prompt = text(record, "card"), text(record, "what"), sub(record, "prompt")
    now = text(prompt, "after") if what == "edit_prompt" else ""
    if card_results.card_of(bid, card) is None or _own_prompt(bid, card) != now:
        raise Conflict(f"{text(record, 'title')}'s question was changed since, so this change cannot be undone")
    _set_own_prompt(bid, card, text(prompt, "before"))
    return _prompt_record(bid, what, card, wording=(now, text(prompt, "before")))


# --- undo --------------------------------------------------------------------------------------------------


def _unmoved(bid: Bid, record: Rec) -> Rec:
    card, was, now = text(record, "card"), sub(record, "before"), sub(record, "after")
    columns, hidden = _read(bid)
    if _where(columns, card) != now:
        raise Conflict(f"{text(record, 'title')} is no longer where that move put it: it was changed since, so the move "
                       "cannot be undone")
    _off(columns, card)
    _put(columns, card, (number(was, "col"), number(was, "at")))
    _commit(bid, columns, hidden)
    return _record(bid, "move", card, before=now, after=_where(columns, card))


def _taken_off(bid: Bid, record: Rec) -> Rec:
    card = text(record, "card")
    try:
        if card == OUTLINE_ID:
            card_results.remove_outline(bid)
        else:
            card_results.delete_card(bid, card)
    except (NotFound, BadRequest) as e:
        raise Conflict(f"{text(record, 'title')} is no longer on this Overview: nothing to undo") from e
    arrangement.mark_arranged(bid)
    return {"what": "remove", "card": card, "title": text(record, "title"), "widget_id": card,
            "before": sub(record, "after"), "after": {"col": None, "at": None}}


def undo(bid: Bid, record: Rec) -> Rec:
    """The inverse of a record, applied to the layout as it is now; returns the record of that inverse. `Conflict` when a move
    cannot be undone because its card is no longer where the move put it, or an added card is already gone."""
    what, card = text(record, "what"), text(record, "card")
    with bid.lock:
        if what == "add":
            return _taken_off(bid, record)
        if what == "arrange":
            return _unarranged(bid, record)
        if what in ("edit_prompt", "reset_prompt"):
            return _prompt_undone(bid, record)
        _known(bid, card)
        if what == "move":
            return _unmoved(bid, record)
        if what == "hide":
            return _shown(bid, card, at=sub(record, "before"))
        if what == "show":
            return _hidden(bid, card)
    raise BadRequest(f"cannot undo a change of kind {what or 'none'}")
