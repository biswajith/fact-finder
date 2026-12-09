"""How the assistant laid out a bid's Overview, kept beside the layout (`overview-plan.json`, DECISIONS 10.11).

The sidecar holds who planned it and when, the role it was read as, whether the reader moved or hid a card by hand
(`arranged_by_reader`: from then on the planner only suggests), whether the standard Overview is shown (`standard`), the
layout the assistant made (`agent_layout`, kept for the way back), a "why" line for each card, the built-in cards left off
(`left_off`) and the suggestions the reader declined. Suggestions are derived when read from the bid as it is now, never stored.

A bid with no sidecar was not laid out by the assistant: every function here does nothing and answers None (or no
suggestions), and the Overview keeps today's behaviour (`layout.py`). The layout file itself is `layout.py`'s.
"""

from __future__ import annotations

from collections.abc import Sequence

from ..bid.manifest import Bid
from ..domain.records import Rec, strs, sub, text
from ..domain.types import Json
from ..ledger import BadRequest, Ledger
from ..store import read_json_or, write_json
from . import cards, profiles, status
from . import layout as L
from . import widgets as w

ALWAYS: tuple[str, ...] = ("gates", "submission", "dates")  # the cards an assistant-planned Overview always shows
PLANNED_BY = "assistant"


def read(bid: Bid) -> Rec | None:
    """The sidecar, or None when the assistant did not lay out this bid's Overview."""
    raw = read_json_or(bid.paths.overview_plan, None)
    return raw if isinstance(raw, dict) and raw.get("planned_by") else None


def write(bid: Bid, plan: Rec) -> None:
    with bid.lock:
        write_json(bid.paths.overview_plan, plan, indent=1)


def _change(bid: Bid, fields: Rec) -> Rec | None:
    with bid.lock:
        plan = read(bid)
        if plan is None:
            return None
        plan = {**plan, **fields}
        write(bid, plan)
        return plan


def locked(bid: Bid) -> tuple[str, ...]:
    """The cards that may not be hidden: Gates, Submission and Key dates on a bid the assistant planned, unless the
    standard Overview is shown. A bid with no sidecar keeps its freedom."""
    plan = read(bid)
    return ALWAYS if plan is not None and text(plan, "planned_by") == PLANNED_BY and plan.get("standard") is not True else ()


def mark_arranged(bid: Bid) -> Rec | None:
    """The reader (or the chat) moved, hid or added a card: the planner only suggests from here."""
    return _change(bid, {"arranged_by_reader": True})


# --- reading order, and the layout file --------------------------------------------------------------------


def names_of(bid: Bid) -> dict[str, str]:
    """Every card the bid can show, with its profile name: a built-in's key, a planned widget's kind, else the widget's ID
    (named in no profile)."""
    out = {k: k for k in L.CARDS}
    for d in w.on_bid(bid):
        out[text(d, "id")] = text(d, "planned") or text(d, "id")
    return out


def reading_order(columns: Sequence[Sequence[str]]) -> list[str]:
    """The cards as they read across the two columns: first of the left, first of the right, second of the left, ..."""
    out: list[str] = []
    for i in range(max((len(c) for c in columns), default=0)):
        out += [c[i] for c in columns if i < len(c)]
    return out


def _known(bid: Bid, keys: Sequence[str]) -> list[str]:
    cards_now = set(names_of(bid))
    return [k for k in keys if k in cards_now]


def _saved(bid: Bid, columns: Sequence[Sequence[str]], hidden: Sequence[str]) -> Rec:
    """Write the layout file with the known cards only (a widget taken off since is dropped)."""
    return L.save(bid.paths, [_known(bid, c) for c in columns], _known(bid, hidden), widgets=w.card_ids(bid))


def agent_columns(plan: Rec) -> tuple[list[list[str]], list[str]]:
    """The columns and hidden cards of the layout the assistant made."""
    layout = sub(plan, "agent_layout")
    raw = layout.get("columns")
    cols = [[k for k in c if isinstance(k, str)] for c in raw if isinstance(c, list)] if isinstance(raw, list) else []
    return (cols + [[], []])[:2], strs(layout, "hidden")


def layout_json(columns: Sequence[Sequence[str]], hidden: Sequence[str]) -> Rec:
    cols: list[Json] = [list(c) for c in columns]
    hid: list[Json] = [*hidden]
    return {"columns": cols, "hidden": hid}


# --- the role, the standard Overview ----------------------------------------------------------------------


def set_role(bid: Bid, role: str) -> Rec | None:
    """Read the Overview as another role: the cards the assistant laid out are put in that role's order. Refused once the
    reader arranged the Overview by hand."""
    with bid.lock:
        plan = read(bid)
        if plan is None:
            return None
        profiles.checked_role(role)
        if plan.get("arranged_by_reader") is True:
            raise BadRequest("the Overview was arranged by hand, so its order is yours: ask the assistant to move a card instead")
        columns, hidden = agent_columns(plan)
        shown = [k for k in reading_order(columns) if k not in hidden]
        names = names_of(bid)
        ordered = profiles.ordered(role, {k: names.get(k, k) for k in shown})
        planned = {**plan, "role": role, "agent_layout": layout_json(profiles.deal(ordered), hidden)}
        write(bid, planned)
        if plan.get("standard") is not True:
            _saved(bid, profiles.deal(ordered), hidden)
        return planned


def show_standard(bid: Bid) -> Rec | None:
    """The standard eight cards in the usual order, with the widgets hidden. The assistant's layout is kept for the way back."""
    with bid.lock:
        plan = read(bid)
        if plan is None:
            return None
        _saved(bid, [[*L.LEFT], [*L.RIGHT]], w.card_ids(bid))
        planned = {**plan, "standard": True}
        write(bid, planned)
        return planned


def back_to_planned(bid: Bid) -> Rec | None:
    """The layout the assistant made, again, with the reader's own arrangement given up: the role is free again (DECISIONS
    10.11). The reader's order is not kept."""
    with bid.lock:
        plan = read(bid)
        if plan is None:
            return None
        columns, hidden = agent_columns(plan)
        _saved(bid, columns, hidden)
        planned = {**plan, "standard": False, "arranged_by_reader": False}
        write(bid, planned)
        return planned


# --- suggestions -------------------------------------------------------------------------------------------


def _show_suggestions(bid: Bid, plan: Rec, sections: Sequence[Rec]) -> list[Rec]:
    """A card left off that now holds something: its rows cite facts."""
    now = status.statuses(sections)
    hidden = set(strs(L.read(bid.paths, w.card_ids(bid)), "hidden"))
    keys = [k for k in strs(plan, "left_off") if k in now and now[k].usable and now[k].written and k in hidden]
    titles = {text(s, "key"): text(s, "title") for s in sections}
    return [{"id": f"show:{k}", "kind": "show", "key": k, "title": titles.get(k, k),
             "text": f"{titles.get(k, k)} was left off, but {now[k].cited} of its rows now cite a fact"} for k in keys]


def _add_suggestions(ledger: Ledger, held: set[str]) -> list[Rec]:
    """A document type read in the bid that has no card of its own, and facts to write one from."""
    facts = ledger.state().facts
    out: list[Rec] = []
    for card in cards.CARDS.values():
        found = len(cards.facts_of(card, facts))
        if card.kind not in held and found and cards.present(ledger.bid, card):
            out.append({"id": f"add:{card.kind}", "kind": "add", "key": card.kind, "title": card.title,
                        "text": f"{card.title}: {card.seen} was read ({found} facts)"})
    return out


def suggestions(ledger: Ledger, sections: Sequence[Rec]) -> list[Rec]:
    """What the assistant would add or show now, derived from the bid as it is: not the ones the reader declined. `sections`
    are `SummaryService.sections(ledger)`. Nothing for a bid the assistant did not lay out."""
    plan = read(ledger.bid)
    if plan is None:
        return []
    found = [*_show_suggestions(ledger.bid, plan, sections), *_add_suggestions(ledger, cards.planned_kinds(ledger.bid))]
    declined = set(strs(plan, "declined"))
    return [s for s in found if text(s, "id") not in declined]


def decline(bid: Bid, suggestion_id: str) -> Rec | None:
    """The reader does not want this suggestion; it is not made again."""
    with bid.lock:
        plan = read(bid)
        if plan is None:
            return None
        declined: list[Json] = [*dict.fromkeys([*strs(plan, "declined"), suggestion_id])]
        return _change(bid, {"declined": declined})
