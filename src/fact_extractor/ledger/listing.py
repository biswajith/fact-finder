"""What the pages show of a bid's facts that is not layout: the views, the filters, the groups, the CSV and the timeline.

Pure functions over the effective fact records (`State.facts`). No file, no model, no web framework.
"""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from ..domain.categories import CATEGORIES
from ..domain.records import Rec, items, number, page_labels, recs, strs, sub, text
from ..text import Span, spans
from ..text import when as _when
from .records import doc_places, document_order

POST_AWARD = "post-award"
_MONEY = re.compile(r"[$€£]\s?\d|\b\d[\d,.]*\s*(?:million|thousand|percent|%)", re.I)
BID_COLUMNS = ("document", "level", "visibility")
CSV_COLUMNS = (
    "category", "category_name", "text", "flags", "status", "page_labels", "sections",
    "citation_ids", "source_text", "note", "problems", "fact_id",
)


def is_split(r: Rec) -> bool:
    """The labelling votes did not all give this fact the same code: worth a look."""
    return len({str(v) for v in items(r, "votes")}) > 1


def is_post_award(r: Rec) -> bool:
    return POST_AWARD in items(r, "flags")


def affects_bid(r: Rec) -> bool:
    """An after-award obligation the bid team still has to weigh now: it is flagged as a risk, or it states an amount that
    belongs in the price."""
    return is_post_award(r) and ("risk" in items(r, "flags") or bool(_MONEY.search(text(r, "text"))))


def in_view(r: Rec, view: str) -> bool:
    """Bid: everything to know, decide or submit before the deadline, plus the after-award obligations that change the
    price or the risk. After award: every obligation of the winner."""
    if view == "Bid":
        return not is_post_award(r) or affects_bid(r)
    if view == "After award":
        return is_post_award(r)
    return True


@dataclass(frozen=True)
class Filters:
    """The query of a fact list. Empty fields do not filter; flags match on any, pages on any citation."""

    q: str = ""
    categories: tuple[str, ...] = ()
    statuses: tuple[str, ...] = ()
    flags: tuple[str, ...] = ()
    pages: tuple[int, int] | None = None
    view: str = "All"
    split_only: bool = False
    edited: bool = False
    include_deleted: bool = False
    docs: tuple[int, ...] = ()
    levels: tuple[int, ...] = ()


def _matches_text(r: Rec, q: str) -> bool:
    return not q or q in text(r, "text").lower() or any(q in text(c, "text").lower() for c in recs(r, "citations"))


def _on_pages(r: Rec, pages: tuple[int, int] | None) -> bool:
    return not pages or any(0 < number(c, "page") and pages[0] <= number(c, "page") <= pages[1] for c in recs(r, "citations"))


def keeps(r: Rec, f: Filters, *, with_categories: bool = True) -> bool:
    """Whether the fact passes every filter (the category filter only when asked)."""
    return (
        (f.include_deleted or not r.get("deleted"))
        and in_view(r, f.view)
        and (not f.split_only or is_split(r))
        and (not with_categories or not f.categories or text(r, "category") in f.categories)
        and (not f.statuses or text(r, "status") in f.statuses)
        and (not f.flags or bool(set(f.flags) & set(strs(r, "flags"))))
        and _matches_text(r, f.q.strip().lower())
        and _on_pages(r, f.pages)
        and (not f.edited or bool(r.get("edited")) or text(r, "origin") != "extracted")
        and (not f.docs or number(r, "doc_no") in f.docs)
        and (not f.levels or number(r, "level") in f.levels)
    )


def filtered(facts: Sequence[Rec], f: Filters, *, with_categories: bool = True) -> list[Rec]:
    """The facts that pass the filters, in document order."""
    return document_order([r for r in facts if keeps(r, f, with_categories=with_categories)])


@dataclass
class Item:
    """What the lists show: one fact, one point stated in several places ("same"), or the items of one list ("list").
    `facts` is in document order."""

    kind: str
    title: str
    facts: list[Rec]

    @property
    def first(self) -> Rec:
        return self.facts[0]


def _governing_first(members: dict[str, list[Rec]], place: dict[int, int]) -> set[str]:
    """Order each group's members (not replaced, then the lowest level, then the latest document); returns the groups whose
    members are all replaced, which show as plain facts."""
    plain: set[str] = set()
    for gid, ms in members.items():
        if any(number(m, "level") for m in ms):
            if all("replaced" in items(m, "flags") for m in ms):
                plain.add(gid)
                continue
            ms.sort(key=lambda m: ("replaced" in items(m, "flags"), number(m, "level") or 9, -place.get(number(m, "doc_no"), 0)))
    return plain


def make_items(records: Sequence[Rec]) -> list[Item]:
    """Collapse grouped facts, keeping the order of `records`: a group sits where its first member is. A group with only
    one member in `records` (the others filtered out) is shown as the plain fact it is. In a bid a group shows its
    governing member first."""
    members: dict[str, list[Rec]] = {}
    for r in records:
        if text(r, "group_id"):
            members.setdefault(text(r, "group_id"), []).append(r)
    plain = _governing_first(members, doc_places(records))
    out: list[Item] = []
    done: set[str] = set()
    for r in records:
        gid = text(r, "group_id")
        if not gid or gid in plain or len(members[gid]) < 2:
            out.append(Item("fact", text(r, "text"), [r]))
        elif gid not in done:
            done.add(gid)
            out.append(Item(text(r, "group_kind") or "list", text(r, "group_title") or text(r, "text"), members[gid]))
    return out


def with_computed(r: Rec) -> Rec:
    """The fact with the fields the lists compute from it."""
    return {**r, "post_award": is_post_award(r), "affects_bid": affects_bid(r), "split": is_split(r)}


# --- timeline -----------------------------------------------------------------------------------


def _short(d: date) -> str:
    return f"{d:%a} {d.day} {d:%b %Y}"


def label(start: str, end: str = "", week: bool = False) -> str:
    """How a day or span of days reads: "Thu 24 Jun 2027", "Mon 9 – Fri 13 Mar 2026", "Mon 30 Mar – Fri 3 Apr 2026",
    "Mon 28 Dec 2026 – Sun 3 Jan 2027", "Week of Mon 9 Mar 2026"."""
    first = date.fromisoformat(start)
    if week:
        return f"Week of {_short(first)}"
    if not end:
        return _short(first)
    last = date.fromisoformat(end)
    if first.year != last.year:
        return f"{_short(first)} – {_short(last)}"
    if first.month != last.month:
        return f"{first:%a} {first.day} {first:%b} – {last:%a} {last.day} {last:%b %Y}"
    return f"{first:%a} {first.day} – {last:%a} {last.day} {last:%b %Y}"


def span_label(s: Span) -> str:
    return label(s.start, s.end, s.week)


def when(sentence: str) -> tuple[str, str, str, str]:
    """The first day or span of days a text names as (YYYY-MM-DD, its last day or "", "Thu 24 Jun 2027", time "14:00"); all
    empty when it names none. A time is given only when the text names a single date."""
    found = spans(sentence)
    if not found:
        return "", "", "", ""
    return found[0].start, found[0].end, span_label(found[0]), _when(sentence)[1]


def timeline(records: Sequence[Rec]) -> list[Rec]:
    """The chosen facts as timeline rows, dated ones in time order, then the undated ones in the order given. A date, the last day of a span
    ("" when none) and a time are read from the fact's stored text, never supplied by the caller. A fact whose keyed value the bid team has changed
    (`value_now`) is dated by the current value when that names a date: `stated_label` is then the date its own text states
    ("" if none, and when the row's date is the fact's own). The text stays the fact's own."""
    rows: list[Rec] = []
    for r in records:
        day, end, name, time = when(text(r, "text"))
        stated = ""
        now = sub(r, "value_now")
        if now:
            d, e, lab, t = when(text(now, "value"))
            if d:
                stated = name
                day, end, name, time = d, e, lab, t
        cites = recs(r, "citations")
        rows.append({
            "fact_id": text(r, "fact_id"), "date": day, "end": end, "label": name, "time": time, "text": text(r, "text"),
            "stated_label": stated,
            "page": page_labels(r), "replaced": "replaced" in items(r, "flags"),
            "doc_no": number(r, "doc_no") or (number(cites[0], "doc_no") if cites else 0),
            "internal": bool(cites) and all(text(c, "visibility") == "internal" for c in cites),
        })
    return sorted(rows, key=lambda x: (text(x, "date") or "9999", text(x, "time") or "99:99"))


# --- CSV -----------------------------------------------------------------------------------------


def external_view(records: Sequence[Rec]) -> list[Rec]:
    """The records an outside reader may see: citations of an internal document are dropped, and a fact left with none (it
    cited only internal sources) is dropped too. A fact that never had a citation stays."""
    out: list[Rec] = []
    for r in records:
        cites = [c for c in recs(r, "citations") if text(c, "visibility") != "internal"]
        if r.get("citations") and not cites:
            continue
        out.append(r if len(cites) == len(recs(r, "citations")) else {**r, "citations": [*cites]})
    return out


def csv_row(r: Rec) -> dict[str, str]:
    cites = recs(r, "citations")
    return {
        "document": text(r, "doc_id"), "level": str(number(r, "level") or ""),
        "visibility": "internal" if any(text(c, "visibility") == "internal" for c in cites) else "external",
        "category": text(r, "category"), "category_name": CATEGORIES.get(text(r, "category"), ""), "text": text(r, "text"),
        "flags": "; ".join(strs(r, "flags")), "status": text(r, "status"), "page_labels": page_labels(r),
        "sections": "; ".join(dict.fromkeys(text(c, "section") for c in cites if text(c, "section"))),
        "citation_ids": "; ".join(text(c, "id") for c in cites), "source_text": " / ".join(text(c, "text") for c in cites),
        "note": text(r, "note"), "problems": "; ".join(strs(r, "problems")), "fact_id": text(r, "fact_id"),
    }


def to_csv(records: Sequence[Rec]) -> bytes:
    """UTF-8 with a byte order mark, so Excel reads it as UTF-8. A bid's CSV has the document, level and visibility columns."""
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=(*CSV_COLUMNS, *BID_COLUMNS))
    w.writeheader()
    for r in records:
        w.writerow(csv_row(r))
    return buf.getvalue().encode("utf-8-sig")


__all__ = ["BID_COLUMNS", "CSV_COLUMNS", "Filters", "Item", "affects_bid", "csv_row", "external_view", "filtered",
           "in_view", "is_post_award", "is_split", "keeps", "label", "make_items", "page_labels", "span_label", "timeline", "to_csv",
           "when", "with_computed"]
