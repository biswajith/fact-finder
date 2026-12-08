"""The Overview the assistant lays out for a bid's first read (docs/DECISIONS.md 14.12, the planned Overview).

In code, from what was read: each built-in card is kept or left off by its status (`status.py`; Gates, Submission and Key
dates are always kept), a card is added for each kind of document read (`cards.py`), and the cards are put in the order of
the reader's role (`profiles.py`) and dealt into the two columns. Only one thing may use a model: when a library widget
would pick at least three facts of this bid, one small call (`OVERVIEW_PICK`) picks up to three of them, by ID; code checks
each ID and its facts again. Every "why" line is a template filled from counts, never a model's words.

It writes the layout (`overview.json`, through `layout.py`) and the sidecar (`arrangement.py`) and adds the widgets to the
bid. It writes no widget: the caller queues the ones in `Planned.to_write`. The model is passed in.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from ..bid.manifest import Bid
from ..domain.records import Rec, strs, text
from ..ledger import Ledger
from ..llm import CompletionClient
from ..text.templates import load
from . import arrangement, cards, profiles, status
from . import layout as L
from . import widgets as w
from .define import json_object
from .sections import BY_KEY

OVERVIEW_PICK = load("fact_extractor.summaries", "prompts/overview-pick.md")
MAX_LIBRARY = 3  # library widgets the assistant adds
MIN_FACTS = 3  # facts of this bid a library widget must pick to be offered, and to be added


@dataclass(frozen=True)
class Planned:
    plan: Rec  # the sidecar as written
    to_write: list[str]  # the widgets added that are written by the app: the caller queues them


def _why(key: str, title: str, *, kind: str, said: str) -> Rec:
    return {"key": key, "title": title, "kind": kind, "text": said}


def _rows(n: int, m: int) -> str:
    return f"{n} of its {m} rows cite a fact in what was read"


# --- the built-in cards ------------------------------------------------------------------------------------


def keep_or_leave(sections: Sequence[Rec]) -> tuple[list[str], list[str], list[Rec]]:
    """The built-in cards kept and left off, in the layout's order, and a why line for each."""
    now = status.statuses(sections)
    kept: list[str] = []
    left: list[str] = []
    why: list[Rec] = []
    for key in L.CARDS:
        st, title = now.get(key), BY_KEY[key].title
        if key in arrangement.ALWAYS:
            kept.append(key)
            why.append(_why(key, title, kind="kept", said=f"{title} kept: it is always shown"))
        elif st is None or not st.written:
            kept.append(key)
            why.append(_why(key, title, kind="kept", said=f"{title} kept: it was not written, so nothing says it is empty"))
        elif st.usable:
            kept.append(key)
            why.append(_why(key, title, kind="kept", said=f"{title} kept: {_rows(st.cited, len(st.rows))}"))
        else:
            left.append(key)
            why.append(_why(key, title, kind="left_off", said=f"{title} left off: nothing on it cites a fact in what was read"))
    return kept, left, why


# --- the cards of the document types -----------------------------------------------------------------------


def document_cards(ledger: Ledger) -> tuple[list[Rec], list[Rec]]:
    """The definitions to add, for each kind of document read that gave facts for its card, and a why line for each kind
    read (a kind with no fact for its card is left off). Nothing for a kind the bid already holds."""
    facts, held = ledger.state().facts, cards.planned_kinds(ledger.bid)
    added: list[Rec] = []
    why: list[Rec] = []
    for card in cards.CARDS.values():
        if card.kind in held or not cards.present(ledger.bid, card):
            continue
        found = len(cards.facts_of(card, facts))
        if found:
            d = cards.definition(card)
            added.append(d)
            why.append(_why(text(d, "id"), card.title, kind="added", said=f"{card.title} added: {card.seen} was read ({found} facts)"))
        else:
            why.append(_why(card.kind, card.title, kind="left_off", said=f"{card.title} left off: {card.seen} was read, but no fact in it fits this card"))
    return added, why


# --- the library -------------------------------------------------------------------------------------------


def _candidates(bid: Bid, facts: Sequence[Rec]) -> dict[str, tuple[Rec, int]]:
    """The library widgets not on the bid that pick at least three of its facts, with how many."""
    shown = set(w.card_ids(bid))
    found = {text(d, "id"): (d, w.preview(w.scope_of(d.get("scope")), facts)["count"]) for d in w.read_library(bid.layout)
             if text(d, "id") not in shown and text(d, "shape") in w.WRITTEN and w.portable(w.scope_of(d.get("scope")))}
    return {i: (d, n) for i, (d, n) in found.items() if isinstance(n, int) and n >= MIN_FACTS}


def _pick_message(shown: Sequence[str], found: dict[str, tuple[Rec, int]]) -> str:
    lines = [f"{i} | {text(d, 'title')} | {text(d, 'about')} | {n} facts of this bid" for i, (d, n) in found.items()]
    return "THE CARDS ALREADY SHOWN\n" + "\n".join(f"- {t}" for t in shown) + "\n\nTHE LIBRARY\n" + "\n".join(lines)


def checked_picks(raw: str, found: dict[str, tuple[Rec, int]], facts: Sequence[Rec]) -> list[str]:
    """The IDs of an answer that stand: each once, a candidate, still picking three facts, at most three."""
    ids = strs(json_object(raw), "pick")
    ok = [i for i in dict.fromkeys(ids) if i in found and len(w.select(w.scope_of(found[i][0].get("scope")), facts)) >= MIN_FACTS]
    return ok[:MAX_LIBRARY]


async def library_picks(model: CompletionClient, bid: Bid, facts: Sequence[Rec], *, shown: Sequence[str]) -> list[tuple[Rec, int]]:
    """The library widgets to add: none, and no call, when none passes the prefilter. A failed call adds none."""
    found = _candidates(bid, facts)
    if not found:
        return []
    try:
        ids = checked_picks(await model.ask(OVERVIEW_PICK, _pick_message(shown, found), "OVERVIEW_PICK"), found, facts)
    except Exception:  # the planned Overview does not wait for a pick: without it the library adds nothing
        return []
    return [found[i] for i in ids]


# --- putting it together -----------------------------------------------------------------------------------


def _layout(role: str, names: dict[str, str], hidden: Sequence[str]) -> Rec:
    order = profiles.ordered(role, names)
    return arrangement.layout_json(profiles.deal(order), hidden)


def _sidecar(role: str, layout: Rec, *, why: Sequence[Rec], left_off: Sequence[str]) -> Rec:
    return {"planned_by": arrangement.PLANNED_BY, "planned_at": w.now(), "role": role, "arranged_by_reader": False,
            "standard": False, "agent_layout": layout, "why": [*why], "left_off": [*left_off], "declined": []}


def _added_why(picked: Sequence[tuple[Rec, int]]) -> list[Rec]:
    return [_why(text(d, "id"), text(d, "title"), kind="library", said=f"{text(d, 'title')} added from the library: {n} facts on this bid")
            for d, n in picked]


async def plan_overview(model: CompletionClient, ledger: Ledger, sections: Sequence[Rec], *,
                        role: str = profiles.DEFAULT_ROLE) -> Planned:
    """Lay out a new bid's Overview. `sections` are `SummaryService.sections(ledger)`, after they were written. A bid the
    assistant already laid out is left as it is."""
    bid = ledger.bid
    with bid.lock:
        existing = arrangement.read(bid)
        if existing is not None:
            return Planned(existing, [])
        profiles.checked_role(role)
        kept, left, why = keep_or_leave(sections)
        added, doc_why = document_cards(ledger)
        picked = await library_picks(model, bid, ledger.state().facts,
                                     shown=[BY_KEY[k].title for k in kept] + [text(d, "title") for d in added])
        names = {**{k: k for k in kept}, **{text(d, "id"): text(d, "planned") for d in added},
                 **{text(d, "id"): text(d, "id") for d, _ in picked}}
        for d in added:
            w.add_own(bid, d)
        for d, _ in picked:
            w.show_from_library(bid, text(d, "id"))
        plan = _sidecar(role, _layout(role, names, left), why=[*why, *doc_why, *_added_why(picked)], left_off=left)
        columns, hidden = arrangement.agent_columns(plan)
        L.save(bid.paths, columns, hidden, widgets=w.card_ids(bid))
        arrangement.write(bid, plan)
        return Planned(plan, [text(d, "id") for d in [*added, *(d for d, _ in picked)] if text(d, "shape") in w.WRITTEN])
