"""Lists inside a section: the run of `list_item` units, each with the sentences written under it.

Pure code over units: no model, no file. A list ends at a heading (the caller cuts sections there) or where a different marker
scheme starts a new list; a page break, a picture, a reading or a table row does not end it.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from ..domain.units import Unit

# the markers a list item can start with, tried in this order; the group is the marker as written
_MARKER = re.compile(
    r"^(?:(?P<bullet>[•●▪◦‣*])\s*|(?P<dash>[-–—])\s+|(?P<pdig>\(\d+\))\s*|(?P<palpha>\([A-Za-z]{1,4}\))\s*"
    r"|(?P<digit>\d+[.)])\s+|(?P<letter>[A-Za-z][.)])\s+|(?P<roman>[ivx]{2,4}[.)])\s+)")
_ROMAN = re.compile(r"^[ivx]+$")


@dataclass(frozen=True)
class Item:
    """One list item: its unit, its marker as written ("" when it has none) and the sentences written under it."""

    id: str
    marker: str
    sentences: tuple[str, ...]


@dataclass(frozen=True)
class ListBlock:
    """A list: the sentences before its first item (its lead-in) and its items in order."""

    lead_in: tuple[str, ...]
    items: tuple[Item, ...]


def marker_of(text: str) -> str:
    """The marker a list item's text starts with (`1.`, `1)`, `(a)`, `a.`, `A.`, `i.`, `(iv)`, `•`, `-`); "" when none."""
    m = _MARKER.match(text.lstrip())
    return m.group(m.lastgroup).strip() if m is not None and m.lastgroup else ""


def scheme_of(marker: str, previous: str) -> str:
    """The kind of marker, so `1.` and `2.` are one scheme and `1)` another. A lone `i`, `v` or `x` is a letter when the
    list before it counts in letters (`h.`, `i.`) and a roman numeral otherwise."""
    if not marker:
        return ""
    if marker[0].isdigit():
        return "1" + marker[-1]
    if marker[0] == "(" and marker[1:-1].isdigit():
        return "(1)"
    core = marker.strip("().)")
    if not core.isalpha():
        return marker  # a bullet or a dash: each its own scheme
    return _letter_scheme(marker, core, previous)


def _letter_scheme(marker: str, core: str, previous: str) -> str:
    """The scheme of a marker in letters: `a.`, `A.`, or roman `i.`, `I.`, each with its brackets and stop."""
    paren = "(" if marker.startswith("(") else ""
    tail = marker[-1]
    upper = core.isupper()
    letters = f"{paren}{'A' if upper else 'a'}{tail}"
    if _ROMAN.match(core.lower()) and (len(core) > 1 or previous != letters):
        return f"{paren}{'I' if upper else 'i'}{tail}"
    return letters


_ROMAN_VALUE = {"i": 1, "v": 5, "x": 10}


def _number(marker: str, scheme: str) -> int:
    """Where a marker counts to: `3.` is 3, `(c)` is 3, `iv.` and `IV.` are 4, `(aa)` is 27."""
    core = marker.strip("().)").lower()
    if core.isdigit():
        return int(core)
    if "i" in scheme.lower():
        values = [_ROMAN_VALUE[c] for c in core]
        return sum(-v if i + 1 < len(values) and v < values[i + 1] else v for i, v in enumerate(values))
    count = 0
    for c in core:  # letters count on past z as aa, ab, ...
        count = count * 26 + ord(c) - 96
    return count


def _counting_marker(u: Unit) -> str:
    """The marker of a sentence or list item when it counts (a number or letters, not a bullet or a dash); else ""."""
    marker = marker_of(u.text) if u.kind in ("sentence", "list_item") else ""
    return marker if marker and (marker[0].isalnum() or marker[0] == "(") else ""


def promoted(units: Sequence[Unit]) -> frozenset[str]:
    """The sentences that are really list items: marker-led sentences that count on from the marker before them in the same
    scheme (`(a)`, `(b)`, ...), in a run of two or more with the list items there. A lone `1.` or `(a)` is not a list."""
    out: set[str] = set()
    chain: list[Unit] = []
    scheme, count = "", 0
    for u in units:
        marker = _counting_marker(u)
        if not marker:
            continue  # no marker that counts: it neither extends nor breaks a run
        kind = scheme_of(marker, scheme)
        if chain and kind == scheme and _number(marker, kind) == count + 1:
            chain.append(u)
        else:
            chain = [u]
            scheme = kind
        count = _number(marker, kind)
        if len(chain) >= 2:
            out.update(c.id for c in chain if c.kind == "sentence")
    return frozenset(out)


@dataclass
class _Open:
    """A list being read."""

    scheme: str
    lead_in: tuple[str, ...]
    items: list[tuple[str, str, list[str]]]  # id, marker, sentence ids

    def freeze(self) -> ListBlock:
        return ListBlock(self.lead_in, tuple(Item(i, m, tuple(s)) for i, m, s in self.items))


def _start(current: _Open | None, u: Unit, lead: list[str]) -> tuple[ListBlock | None, _Open]:
    """The list the item `u` goes into, with the list it closed (if any): the open one, or a new one when its scheme differs."""
    closed: ListBlock | None = None
    marker = marker_of(u.text)
    scheme = scheme_of(marker, current.scheme if current is not None else "")
    if current is None or current.scheme != scheme:
        closed = current.freeze() if current is not None else None
        current = _Open(scheme, tuple(lead), [])
        lead.clear()
    current.items.append((u.id, marker, []))
    return closed, current


def lists_of(units: Sequence[Unit]) -> tuple[ListBlock, ...]:
    """The lists of one section's units (in document order). A run of marker-led sentences counts as items too (see
    `promoted`). Sentences between two items belong to the earlier one, the ones before the first item are its lead-in, and
    the ones after the last item stay with it."""
    done: list[ListBlock] = []
    current: _Open | None = None
    lead: list[str] = []
    items = promoted(units)
    for u in units:
        if u.kind == "list_item" or u.id in items:
            closed, current = _start(current, u, lead)
            done.extend([closed] if closed is not None else [])
        elif u.kind == "sentence":
            (current.items[-1][2] if current is not None else lead).append(u.id)
    if current is not None:
        done.append(current.freeze())
    return tuple(done)
