"""Overview widgets (docs/overview-widgets-proposal.md): a summary written from a prompt, shown as a card on the Overview.

A definition says what a widget is: a title, what it should show (`about`, the task the writer is given), which facts it is
written from (`scope`), how it is drawn (`shape`: a write-up, a table with its `columns`, or a chart pinned from the chat)
and when it is written (`refresh`). It holds nothing of one bid, so the
library's definitions run on any bid. What was written for a bid is kept apart, under the widget's ID.

The built-in cards are not widgets here: they are the summary sections, written as before (`service.py`).

A scope may name `playbooks` (document types: only the facts of documents read as one of them join). A card of shape
`changes` is not written: it counts what the documents changed from the ledger (`changes_counts`). A widget the assistant
planned from a document type has `planned` set to that kind (summaries/planner.py); every other widget has none.

The reader never sees a scope as categories and words: the page shows the facts it selects and where they come from, and
the reader corrects them in words (`define.refine`).
"""

from __future__ import annotations

import re
import secrets
import threading
from collections.abc import Sequence
from datetime import datetime, timezone

from ..bid.manifest import Bid
from ..domain.categories import CATEGORIES
from ..domain.records import Rec, is_example, is_replaced, items, number, recs, strs, sub, text
from ..domain.types import Json
from ..ledger import BadRequest, NotFound
from ..store import Layout, read_json_or, write_json
from . import card_results
from .card_defs import OUTLINE_ID
from .writeup import MAX_FACTS

WIDGET_ID = re.compile(r"^wg_[0-9a-f]{10}$")
PLAYBOOK_NAME = re.compile(r"^[a-z0-9-]{1,40}$")
SHAPES = ("writeup", "table", "chart", "changes")  # a chart is only ever pinned from the chat: the model never writes one for a widget
COUNTED = ("chart", "changes")  # the shapes the app never writes: a chart is pinned, the changes are counted from the ledger
WRITTEN = ("writeup", "table")  # the shapes the app writes
MIN_COLUMNS = 2
MAX_COLUMNS = 5
MAX_COLUMN = 40
REFRESH = ("on_open", "by_hand")
SOURCES = {1: "the RFP and addenda", 2: "the call", 3: "the team", 4: "our notes"}
FLAGS = {  # the flags a widget may pick facts by, as DEFINE and REFINE are told them (playbooks/shared/flags.md); never
    # `example`: an example feeds no widget (`select`)
    "post-award": "only the winner is bound by it: it applies after the contract is awarded",
    "mandatory": "the buyer requires it",
    "desirable": "the buyer would like it, but does not require it",
    "risk": "it shifts cost, liability or control onto the bidder",
    "unclear": "the bid team must ask the buyer before acting on it",
    "tentative": "given as a guess or estimate, not as settled",
}
MAX_WORDS = 12
MAX_TITLE = 80
MAX_ABOUT = 600
SAMPLES = 5
CHANGE_FIELDS = ("values", "replaced", "removed", "kept", "stale", "added", "settled", "raised", "corrections")  # as the Changes page
CHANGED = 20  # facts a correction dropped or added, listed for the reader

_LIBRARY_LOCK = threading.Lock()


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_id() -> str:
    return "wg_" + secrets.token_hex(5)


# --- the scope ---------------------------------------------------------------------------------------------


def _words(raw: Json) -> list[str]:
    found = [w.strip().lower() for w in raw if isinstance(w, str) and w.strip()] if isinstance(raw, list) else []
    return list(dict.fromkeys(found))[:MAX_WORDS]


def scope_of(raw: Json) -> Rec:
    """A scope with only what it may hold: known categories and flags, at most twelve words, sources 1 to 4, fact IDs."""
    r = raw if isinstance(raw, dict) else {}
    codes: list[Json] = [c for c in dict.fromkeys(strs(r, "codes")) if c in CATEGORIES]
    flags: list[Json] = [f for f in dict.fromkeys(strs(r, "flags")) if f in FLAGS]
    levels: list[Json] = [*sorted(n for n in _levels(r) if n in SOURCES)]
    words: list[Json] = [*_words(r.get("words"))]
    without: list[Json] = [*_words(r.get("without"))]
    ids: list[Json] = [*dict.fromkeys(strs(r, "fact_ids"))]
    out: Rec = {"codes": codes, "flags": flags, "words": words, "skip_levels": levels, "without": without, "fact_ids": ids}
    kinds: list[Json] = [*list(dict.fromkeys(p for p in strs(r, "playbooks") if PLAYBOOK_NAME.match(p)))[:MAX_WORDS]]
    if kinds:  # only when it names some: a scope without document types is stored and sent as before
        out["playbooks"] = kinds
    return out


def _levels(scope: Rec) -> set[int]:
    raw = scope.get("skip_levels")
    return {n for n in raw if isinstance(n, int)} if isinstance(raw, list) else set()


def _has(body: str, word: str) -> bool:
    """Whether a word or word beginning starts a word of the text: "cover" finds "coverage", never "recovery"."""
    return re.search(r"(?<![a-z0-9])" + re.escape(word), body) is not None


def _fits(f: Rec, scope: Rec) -> bool:
    body = text(f, "text").lower()
    codes = strs(scope, "codes")
    words = strs(scope, "words")
    flags = strs(scope, "flags")
    kinds = strs(scope, "playbooks")
    return ((not kinds or text(f, "playbook").split("@")[0] in kinds)
            and (not codes or text(f, "category") in codes or text(f, "also") in codes)
            and (not flags or any(x in items(f, "flags") for x in flags))
            and (not words or any(_has(body, w) for w in words))
            and not any(_has(body, w) for w in strs(scope, "without"))
            and number(f, "level", 1) not in _levels(scope))


def select(scope: Rec, facts: Sequence[Rec]) -> list[Rec]:
    """The facts a widget is written from, in document order: the named ones for a pinned widget, else those its categories
    and words fit. Deleted and replaced facts never join (DECISIONS 10.8), nor an example: it is no requirement (3.16)."""
    live = [f for f in facts if not f.get("deleted") and not is_replaced(f) and not is_example(f)]
    ids = set(strs(scope, "fact_ids"))
    chosen = [f for f in live if text(f, "fact_id") in ids] if ids else [f for f in live if _fits(f, scope)]
    return chosen[:MAX_FACTS]


def sources(facts: Sequence[Rec]) -> list[Json]:
    """Where the facts come from, as the reader thinks of it: so many from the RFP, so many from the call."""
    counts: dict[int, int] = {}
    for f in facts:
        counts[number(f, "level", 1)] = counts.get(number(f, "level", 1), 0) + 1
    return [{"level": lv, "label": SOURCES.get(lv, "other sources"), "count": n} for lv, n in sorted(counts.items())]


def preview(scope: Rec, facts: Sequence[Rec]) -> Rec:
    """What the reader checks before a widget is written: how many facts, from where, and a few of them."""
    chosen = select(scope, facts)
    return {"count": len(chosen), "sources": sources(chosen), "samples": [_sample(f) for f in chosen[:SAMPLES]]}


def _sample(f: Rec) -> Json:
    return {"fact_id": text(f, "fact_id"), "text": text(f, "text"), "level": number(f, "level", 1)}


def difference(before: Rec, after: Rec, facts: Sequence[Rec]) -> Rec:
    """The facts a correction dropped and added, so the reader sees what it cost and not only the count."""
    was, now = select(before, facts), select(after, facts)
    was_ids, now_ids = {text(f, "fact_id") for f in was}, {text(f, "fact_id") for f in now}
    dropped = [f for f in was if text(f, "fact_id") not in now_ids]
    added = [f for f in now if text(f, "fact_id") not in was_ids]
    return {"dropped": [_sample(f) for f in dropped[:CHANGED]], "dropped_count": len(dropped),
            "added": [_sample(f) for f in added[:CHANGED]], "added_count": len(added)}


def portable(scope: Rec) -> bool:
    """Whether a scope can run on another bid: a list of one bid's facts cannot."""
    return not strs(scope, "fact_ids")


# --- definitions ----------------------------------------------------------------------------------------------


def checked_fields(fields: Rec) -> Rec:
    """The fields of a definition the reader may set, checked."""
    title, about = text(fields, "title").strip(), text(fields, "about").strip()
    if not title or len(title) > MAX_TITLE:
        raise BadRequest(f"a widget needs a title of 1 to {MAX_TITLE} characters")
    if not about or len(about) > MAX_ABOUT:
        raise BadRequest(f"say what the widget should show, in 1 to {MAX_ABOUT} characters")
    refresh = text(fields, "refresh", "on_open")
    if refresh not in REFRESH:
        raise BadRequest(f"refresh must be one of {', '.join(REFRESH)}")
    return {"title": title, "about": about, "scope": scope_of(fields.get("scope")), "refresh": refresh}


def columns_of(raw: Json) -> list[Json]:
    """A table's column names: trimmed, short, no repeats, at most five."""
    names: list[Json] = [c.strip()[:MAX_COLUMN] for c in raw if isinstance(c, str) and c.strip()] if isinstance(raw, list) else []
    return [*dict.fromkeys(names)][:MAX_COLUMNS]


def checked_form(fields: Rec) -> Rec:
    """How a written widget is drawn, checked: a write-up, or a table of 2 to 5 columns."""
    shape = text(fields, "shape", "writeup")
    if shape not in WRITTEN:
        raise BadRequest(f"a widget is written as one of {', '.join(WRITTEN)}")
    columns = columns_of(fields.get("columns")) if shape == "table" else []
    if shape == "table" and len(columns) < MIN_COLUMNS:
        raise BadRequest(f"a table needs {MIN_COLUMNS} to {MAX_COLUMNS} columns")
    return {"shape": shape, "columns": columns}


def form_of(raw: Rec, fallback: Rec) -> Rec:
    """The shape and columns a model answered, or `fallback` where they cannot stand: a table needs two columns."""
    shape = text(raw, "shape") if text(raw, "shape") in WRITTEN else text(fallback, "shape", "writeup")
    columns = columns_of(raw.get("columns")) or [*strs(fallback, "columns")]
    if shape == "table" and len(columns) >= MIN_COLUMNS:
        return {"shape": "table", "columns": columns}
    return {"shape": "writeup", "columns": []}


def definition(fields: Rec, *, shape: str, made: str, planned: str = "") -> Rec:
    """A new definition, version 1. `planned` is the kind of card the assistant planned it as (stored only when set)."""
    if shape not in SHAPES:
        raise BadRequest(f"shape must be one of {', '.join(SHAPES)}")
    form: Rec = {"shape": shape, "columns": []} if shape in COUNTED else checked_form({**fields, "shape": shape})
    kind: Rec = {"planned": planned} if planned else {}
    return {"id": new_id(), **checked_fields(fields), **form, **kind, "version": 1, "made": made, "created": now()}


def changes_counts(entries: Sequence[Rec]) -> Rec:
    """What the documents changed, counted from the ledger's `document_changes`: the documents that changed something, the
    values that moved, and the keyed facts a document replaced the place of without restating (they stay current)."""
    shown = [e for e in entries if any(e.get(k) for k in CHANGE_FIELDS)]
    return {"documents": len(shown), "moved": sum(len(items(e, "values")) for e in shown),
            "kept": sum(len(items(e, "kept")) for e in shown)}


# --- the stores ---------------------------------------------------------------------------------------------


def read_bid(bid: Bid) -> Rec:
    """The bid's widgets file: `own` definitions, `from_library` IDs it shows, and `written`, by widget ID."""
    raw = read_json_or(bid.paths.widgets, {})
    data = raw if isinstance(raw, dict) else {}
    own: list[Json] = [*recs(data, "own")]
    shown: list[Json] = [*strs(data, "from_library")]
    return {"own": own, "from_library": shown, "written": sub(data, "written")}


def write_bid(bid: Bid, data: Rec) -> None:
    write_json(bid.paths.widgets, data, indent=1)


def read_library(layout: Layout) -> list[Rec]:
    raw = read_json_or(layout.library, {})
    return recs(raw, "widgets") if isinstance(raw, dict) else []


def write_library(layout: Layout, defs: Sequence[Rec]) -> None:
    widgets: list[Json] = [*defs]
    write_json(layout.library, {"widgets": widgets}, indent=1)


def on_bid(bid: Bid) -> list[Rec]:
    """The widgets the bid shows, its own and the library's, each with its `origin`. A library widget deleted from the
    library is gone from every bid."""
    data = read_bid(bid)
    library = {text(d, "id"): d for d in read_library(bid.layout)}
    own = [{**d, "origin": "bid"} for d in recs(data, "own")]
    shared = [{**library[i], "origin": "library"} for i in strs(data, "from_library") if i in library]
    return own + shared


def find(bid: Bid, widget_id: str) -> Rec:
    found = next((d for d in on_bid(bid) if text(d, "id") == widget_id), None)
    if found is None:
        raise NotFound(f"no widget {widget_id} on this bid")
    return found


def card_ids(bid: Bid) -> list[str]:
    """The cards the Overview may show besides the eight system ones: the bid's widgets, the cards added to the bid (a reader's, the
    chat's, an accepted suggestion), and the Response outline card once it is added."""
    added = [c.id for c in card_results.cards_of(bid) if c.kind not in ("system", "mirror")]
    mirror = [OUTLINE_ID] if card_results.outline_on(bid) else []
    return [*(text(d, "id") for d in on_bid(bid)), *added, *mirror]


# --- changes -------------------------------------------------------------------------------------------------


def add_own(bid: Bid, d: Rec) -> Rec:
    with bid.lock:
        data = read_bid(bid)
        data["own"] = [*recs(data, "own"), d]
        write_bid(bid, data)
    return d


def add_to_library(bid: Bid, d: Rec) -> Rec:
    """A new library definition, shown on this bid too."""
    with _LIBRARY_LOCK:
        write_library(bid.layout, [*read_library(bid.layout), d])
    show_from_library(bid, text(d, "id"))
    return d


def show_from_library(bid: Bid, widget_id: str) -> None:
    if widget_id not in {text(d, "id") for d in read_library(bid.layout)}:
        raise NotFound(f"no library widget {widget_id}")
    with bid.lock:
        data = read_bid(bid)
        if widget_id not in strs(data, "from_library"):
            data["from_library"] = [*strs(data, "from_library"), widget_id]
            write_bid(bid, data)


def update(bid: Bid, widget_id: str, fields: Rec) -> Rec:
    """Change a definition the reader may change: its version goes up, so what was written from the old one is out of date.
    A library widget is changed for every bid that shows it."""
    d = find(bid, widget_id)
    form = checked_form(fields) if text(d, "shape") in WRITTEN else {}  # a pinned chart stays a chart
    changed: Rec = {**{k: v for k, v in d.items() if k != "origin"}, **checked_fields(fields), **form, "version": number(d, "version", 1) + 1}
    if text(d, "origin") == "library":
        with _LIBRARY_LOCK:
            write_library(bid.layout, [changed if text(x, "id") == widget_id else x for x in read_library(bid.layout)])
    else:
        with bid.lock:
            data = read_bid(bid)
            data["own"] = [changed if text(x, "id") == widget_id else x for x in recs(data, "own")]
            write_bid(bid, data)
    return {**changed, "origin": text(d, "origin")}


def move_to_library(bid: Bid, widget_id: str, scope: Rec) -> Rec:
    """A widget of this bid becomes a library widget with a scope that runs on any bid. It keeps its ID, so the card and
    what was written stay; the version goes up, as the scope may have changed."""
    d = find(bid, widget_id)
    if text(d, "origin") != "bid":
        raise BadRequest("this widget is already in the library")
    if text(d, "shape") not in WRITTEN or not portable(scope):
        raise BadRequest("only a written widget with facts chosen by kind can go to the library")
    moved: Rec = {**{k: v for k, v in d.items() if k != "origin"}, "scope": scope, "refresh": "on_open",
                  "version": number(d, "version", 1) + 1, "made": f"{text(d, 'made')}; saved to the library"}
    with _LIBRARY_LOCK:
        write_library(bid.layout, [*read_library(bid.layout), moved])
    with bid.lock:
        data = read_bid(bid)
        data["own"] = [x for x in recs(data, "own") if text(x, "id") != widget_id]
        data["from_library"] = [*strs(data, "from_library"), widget_id]
        write_bid(bid, data)
    return {**moved, "origin": "library"}


def remove(bid: Bid, widget_id: str) -> None:
    """Take a widget off this bid: its own definition goes, a library one stays in the library."""
    find(bid, widget_id)
    with bid.lock:
        data = read_bid(bid)
        data["own"] = [x for x in recs(data, "own") if text(x, "id") != widget_id]
        data["from_library"] = [i for i in strs(data, "from_library") if i != widget_id]
        data["written"] = {k: v for k, v in sub(data, "written").items() if k != widget_id}
        write_bid(bid, data)


def delete_from_library(layout: Layout, widget_id: str) -> None:
    """Delete a library widget. Bids that showed it drop it when they next read their widgets."""
    with _LIBRARY_LOCK:
        defs = read_library(layout)
        if widget_id not in {text(d, "id") for d in defs}:
            raise NotFound(f"no library widget {widget_id}")
        write_library(layout, [d for d in defs if text(d, "id") != widget_id])


def save_written(bid: Bid, widget_id: str, fields: Rec) -> None:
    """Merge `fields` into what was written for one widget."""
    with bid.lock:
        data = read_bid(bid)
        written = sub(data, "written")
        written[widget_id] = {**sub(written, widget_id), **fields}
        data["written"] = written
        write_bid(bid, data)
