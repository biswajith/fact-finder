"""Step 1 of the outline: gather what the model is shown, from the bid, never from the model.

The items to answer (each with a label R1, C1, G1 ... and the heading of the buyer's document it comes from; a requirement and a
pass/fail condition with the same facts are twins, and only the pass/fail condition is placed), what the buyer says about
submission and layout, the headings and tables of the buyer's documents, and when the response is due. Also: the facts and
documents that are internal (a call, deal notes) and so never go to a model, and a fingerprint that tells later whether the bid
changed since an outline.
"""

from __future__ import annotations

import collections
import hashlib
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, replace
from pathlib import Path

from ..bid.manifest import Bid, BidDocument
from ..domain.records import Rec, number, rec_list, strs, text
from ..domain.types import Json
from ..ledger import Ledger, State
from ..matrix import View
from ..matrix.model import NONE, VOLUME, WHOLE, split_ref
from .lists import build_lists, current_facts
from .model import Item

INTERNAL_PLAYBOOKS = ("call-transcript", "deal-notes")
LAYOUT_CODE = "S"  # submission and layout; evaluation facts (E) are criteria, shown with their labels
DUE_KEY = "proposal.due"
LABEL = {"requirement": "R", "criterion": "C", "gate": "G"}
LIST_NAME = {"requirement": "Requirements", "criterion": "Scoring criteria", "gate": "Pass/fail conditions"}


@dataclass(frozen=True)
class Entry:
    """One item to answer, with the label the model knows it by."""

    label: str  # R1, C1, G1 ...
    item: Item
    hint: str  # where the compliance matrix places it, in words; "" when it does not
    heading: str  # the heading of the buyer's document it comes from; "" when unknown
    twin: str = ""  # a G entry: the label of the R entry with the same facts; an R entry: its G twin's label; "" when none


@dataclass(frozen=True)
class Gathered:
    items: tuple[Entry, ...]
    layout_facts: list[Rec]  # fact_id, category, text of what the buyer says about submission and layout (S facts)
    buyer_docs: list[BidDocument]
    internal_docs: list[BidDocument]
    headings: list[Rec]  # ref, doc_no, title, page, units
    tables: list[Rec]  # ref, doc_no, table_id, section, page, rows, start, all_rows
    facts: list[Rec]  # the buyer's facts in force
    units_by_doc: dict[int, list[Rec]]  # doc no -> the units of that buyer document, in stored order
    due: Rec | None = None  # `due_of`: {"value", "source", "doc", "fact_id", "set_on"}; None when the bid has no due date

    @property
    def answer_items(self) -> list[Entry]:
        """The requirements and pass/fail conditions the model places: an R entry with a G twin is placed as its twin."""
        return [x for x in self.items if x.item.list == "gate" or (x.item.list == "requirement" and not x.twin)]

    @property
    def place_criteria(self) -> list[Entry]:
        """The evaluation statements (C entries), placed in their own batches."""
        return [x for x in self.items if x.item.list == "criterion"]

    @property
    def twins(self) -> dict[str, str]:
        """R label -> the label of its G twin."""
        return {x.label: x.twin for x in self.items if x.item.list == "requirement" and x.twin}

    @property
    def by_label(self) -> dict[str, Entry]:
        return {x.label: x for x in self.items}


def one_line(s: str, n: int = 0) -> str:
    s = re.sub(r"\s+", " ", s).strip()
    return s[:n] if n else s


def _readable(place: str, names: Mapping[str, str]) -> str:
    if place == WHOLE:
        return "the whole proposal"
    if place == NONE:
        return "not in the proposal"
    if place.startswith(VOLUME):
        return "all of " + place[len(VOLUME):]
    return names.get(place, place)


def _place_names(view: View) -> dict[str, str]:
    return {p.key: (f"{p.label}: {p.title}" if p.title and p.title not in p.label else p.label) for p in view.parts}


def _heading_rows(no: int, units: list[Rec], headings: list[Rec]) -> None:
    """The headings of one document, once each in order, with the page each first appears on and the units under it."""
    seen: collections.OrderedDict[str, Json] = collections.OrderedDict()
    count = collections.Counter(text(u, "section") for u in units)
    for u in units:
        sec = text(u, "section")
        if sec and sec not in seen:
            seen[sec] = u.get("page")
    for sec, page in seen.items():
        headings.append({"ref": f"H{len(headings) + 1}", "doc_no": no, "title": sec, "page": page, "units": count[sec]})


def _table_rows(no: int, units: list[Rec], tables: list[Rec]) -> None:
    """The tables of one document: its table rows grouped by the table they belong to."""
    groups: collections.OrderedDict[str, list[Rec]] = collections.OrderedDict()
    for u in units:
        if u.get("kind") == "table_row":
            groups.setdefault(re.sub(r"r\d+$", "", text(u, "id")), []).append(u)
    for tid, rows in groups.items():
        tables.append({"ref": f"T{len(tables) + 1}", "doc_no": no, "table_id": tid, "section": rows[0].get("section", ""),
                       "page": rows[0].get("page"), "rows": len(rows), "start": one_line(text(rows[0], "text"), 200),
                       "all_rows": [one_line(text(r, "text")) for r in rows]})


def _read_units(bid: Bid, d: BidDocument) -> list[Rec]:
    return rec_list(json.loads(Path(bid.layout.result(d.doc_id, d.result).units).read_text()))


def _document_parts(bid: Bid, buyer_docs: list[BidDocument]
                    ) -> tuple[list[Rec], list[Rec], dict[int, list[Rec]], dict[tuple[int, str], str]]:
    """The headings, the tables, the units of each buyer document, and the heading each unit sits under."""
    headings: list[Rec] = []
    tables: list[Rec] = []
    units_by_doc: dict[int, list[Rec]] = {}
    section_of: dict[tuple[int, str], str] = {}
    for d in buyer_docs:
        if not d.result:
            continue
        units = _read_units(bid, d)
        units_by_doc[d.no] = units
        for u in units:
            section_of[(d.no, text(u, "id"))] = text(u, "section")
        _heading_rows(d.no, units, headings)
        _table_rows(d.no, units, tables)
    return headings, tables, units_by_doc, section_of


def _source_heading(it: Item, section_of: Mapping[tuple[int, str], str], by_fact: Mapping[str, Rec]) -> str:
    """The heading(s) the item comes from: its units' sections, else its facts' citations' sections. "" when unknown."""
    found = [section_of.get(split_ref(ref), "") for ref in it.units]
    if not any(found):
        for fid in it.fact_ids:
            for c in _citations(by_fact.get(fid)):
                if number(c, "level", 1) == 1:
                    found.append(text(c, "section"))
    return "; ".join(list(dict.fromkeys(x for x in found if x))[:2])


def _citations(fact: Rec | None) -> list[Rec]:
    raw = (fact or {}).get("citations")
    return [c for c in raw if isinstance(c, dict)] if isinstance(raw, list) else []


def _entries(items_raw: list[Item], names: Mapping[str, str], *, section_of: Mapping[tuple[int, str], str],
             by_fact: Mapping[str, Rec]) -> tuple[Entry, ...]:
    counter: collections.Counter[str] = collections.Counter()
    out: list[Entry] = []
    for it in items_raw:
        counter[it.list] += 1
        hint = "; ".join(_readable(p, names) for p in it.places)
        out.append(Entry(f"{LABEL[it.list]}{counter[it.list]}", it, hint, _source_heading(it, section_of, by_fact)))
    return _with_twins(out)


def _with_twins(entries: list[Entry]) -> tuple[Entry, ...]:
    """Pair each G entry with the first R entry, in list order and not yet paired, whose facts are exactly the same set."""
    reqs = [x for x in entries if x.item.list == "requirement"]
    gate_of: dict[str, str] = {}  # R label -> G label
    for g in (x for x in entries if x.item.list == "gate"):
        r = next((r for r in reqs if r.label not in gate_of and set(r.item.fact_ids) == set(g.item.fact_ids)), None)
        if r is not None:
            gate_of[r.label] = g.label
    twin_of = {**gate_of, **{g: r for r, g in gate_of.items()}}
    return tuple(replace(x, twin=twin_of.get(x.label, "")) for x in entries)


def _doc_name(doc_id: str, docs: list[BidDocument]) -> str:
    return next((d.label or d.file_name for d in docs if d.doc_id == doc_id), "")


def due_of(state: State, docs: list[BidDocument], internal: set[str]) -> Rec | None:
    """When the response is due: the bid's current value of `proposal.due` (the Overview's value), and where it comes from.
    {"value", "source": "team"|"document"|"internal", "doc", "fact_id", "set_on"}; None when the bid has no value. A value the
    team set (a live `set_value` entry) is the team's, with the day it was set. Otherwise it comes from the documents (also when
    a document retired the team's value, DECISIONS 7.5): the first fact stating it. `docs` are the buyer's documents, the only
    ones ever named; a value from a call or deal notes (`internal` fact IDs) names nothing."""
    v = state.value(DUE_KEY)
    value = text(v, "value") if v else ""
    if v is None or not value:
        return None
    entry = next((e for e in state.live if v.get("entry_id") and e.get("id") == v.get("entry_id")), None)
    if entry is not None:
        return {"value": value, "source": "team", "doc": "", "fact_id": "", "set_on": text(entry, "at")[:10]}
    ids = strs(v, "fact_ids")
    fid = next((i for i in ids if text(state.get(i) or {}, "value") == value), ids[0] if ids else "")
    if fid in internal:
        return {"value": value, "source": "internal", "doc": "", "fact_id": "", "set_on": ""}
    doc = _doc_name(text(state.get(fid) or {}, "doc_id"), docs)
    return {"value": value, "source": "document", "doc": doc, "fact_id": fid, "set_on": ""}


def _internal_ids(state: State, internal_docs: list[BidDocument]) -> set[str]:
    docs = {d.doc_id for d in internal_docs}
    return {text(f, "fact_id") for f in state.facts if number(f, "level", 1) != 1 or text(f, "doc_id") in docs}


def internal_fact_ids(ledger: Ledger) -> set[str]:
    """The facts that must never be named or quoted: those not of a buyer document (level 1), and those of a document with an
    internal playbook (a call, deal notes), deleted ones included."""
    docs = [d for d in ledger.bid.manifest().documents if d.playbook in INTERNAL_PLAYBOOKS]
    return _internal_ids(ledger.state(), docs)


def gather(bid: Bid, ledger: Ledger, view: View) -> Gathered:
    items_raw = build_lists(ledger, view)
    cur = current_facts(ledger)
    by_fact = {text(f, "fact_id"): f for f in cur}
    layout_facts: list[Rec] = [{"fact_id": text(f, "fact_id"), "category": text(f, "category"), "text": text(f, "text")}
                               for f in cur if text(f, "category") == LAYOUT_CODE]
    docs_all = bid.manifest().documents
    buyer_docs = [d for d in docs_all if d.playbook not in INTERNAL_PLAYBOOKS]
    internal_docs = [d for d in docs_all if d.playbook in INTERNAL_PLAYBOOKS]
    headings, tables, units_by_doc, section_of = _document_parts(bid, buyer_docs)
    entries = _entries(items_raw, _place_names(view), section_of=section_of, by_fact=by_fact)
    state = ledger.state()
    due = due_of(state, buyer_docs, _internal_ids(state, internal_docs))
    return Gathered(entries, layout_facts, buyer_docs, internal_docs, headings, tables, cur, units_by_doc, due)


def internal_guard(ledger: Ledger, gathered: Gathered) -> tuple[list[str], list[str]]:
    """The texts of the facts and the names of the documents that must never be in a prompt: (texts, names)."""
    texts = [text(f, "text") for f in ledger.state().visible() if number(f, "level", 1) != 1 and len(text(f, "text")) > 20]
    names = [d.doc_id for d in gathered.internal_docs] + [d.file_name for d in gathered.internal_docs]
    return texts, names


def fingerprint(gathered: Gathered, view: View) -> str:
    """Sixteen hex digits that change when an item, its places, a part of the buyer's structure or the due date (its value,
    where it comes from, and the day the team set it) changes."""
    due = gathered.due or {}
    content = ([[e.item.key, e.item.text, [*e.item.places]] for e in gathered.items]
               + [[p.key, p.label, p.title, p.cite] for p in view.parts]
               + [["due", text(due, "value"), text(due, "source"), text(due, "set_on")]])
    return hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()[:16]


def made_from(gathered: Gathered, view: View, record: Rec) -> bool:
    """Whether the outline `record` was made from the bid as `gathered` shows it now (its `built_from` fingerprint)."""
    return fingerprint(gathered, view) == text(record, "built_from")


def changed_since(ledger: Ledger, view: View, record: Rec) -> bool:
    """Whether the bid's items, their places, its parts or its due date changed since the outline `record` was made."""
    return not made_from(gather(ledger.bid, ledger, view), view, record)
