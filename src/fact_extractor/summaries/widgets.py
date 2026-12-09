"""The library of widget definitions and the scope that picks facts (docs/overview-widgets-proposal.md).

A library definition says what a widget is: a title, what it should show (`about`, the task a card's prompt is made from) and
which facts it picks on any bid (`scope`). The Overview offers one as a suggestion (`suggestions.py`); accepting it makes a card
of its title and description (`card_results.add_card`). The card is written by the card runner (`chat/card_runner.py`). A bid's
own widgets and written widgets from before the cards are never read.

A scope may name `playbooks` (document types: only the facts of documents read as one of them join). The reader never sees a
scope as categories and words: the facts it selects are counted for a suggestion.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import datetime, timezone

from ..bid.manifest import Bid
from ..domain.categories import CATEGORIES
from ..domain.records import Rec, is_example, is_replaced, items, number, recs, strs, text
from ..domain.types import Json
from ..store import Layout, read_json_or
from . import card_results
from .card_defs import OUTLINE_ID
from .writeup import MAX_FACTS

PLAYBOOK_NAME = re.compile(r"^[a-z0-9-]{1,40}$")
WRITTEN = ("writeup", "table")  # the shapes a library widget may have: a card is made from the ones that are written
MIN_COLUMNS = 2
MAX_COLUMNS = 5
MAX_COLUMN = 40
SOURCES = (1, 2, 3, 4)  # the levels of a fact: the RFP and addenda, the call, the team, our notes
FLAGS = {  # the flags a widget may pick facts by, (playbooks/shared/flags.md); never
    # `example`: an example feeds no widget (`select`)
    "post-award": "only the winner is bound by it: it applies after the contract is awarded",
    "mandatory": "the buyer requires it",
    "desirable": "the buyer would like it, but does not require it",
    "risk": "it shifts cost, liability or control onto the bidder",
    "unclear": "the bid team must ask the buyer before acting on it",
    "tentative": "given as a guess or estimate, not as settled",
}
MAX_WORDS = 12


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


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


def portable(scope: Rec) -> bool:
    """Whether a scope can run on another bid: a list of one bid's facts cannot."""
    return not strs(scope, "fact_ids")


# --- the stores ---------------------------------------------------------------------------------------------


def read_library(layout: Layout) -> list[Rec]:
    raw = read_json_or(layout.library, {})
    return recs(raw, "widgets") if isinstance(raw, dict) else []


def card_ids(bid: Bid) -> list[str]:
    """The cards the Overview may show besides the eight system ones: the cards added to the bid (a reader's, the chat's, an accepted
    suggestion), and the Response outline card once it is added."""
    added = [c.id for c in card_results.cards_of(bid) if c.kind not in ("system", "mirror")]
    mirror = [OUTLINE_ID] if card_results.outline_on(bid) else []
    return [*added, *mirror]
