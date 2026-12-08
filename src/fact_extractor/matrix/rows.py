"""The rows of the matrix, made in code from the blocks, the buyer's facts and the units of its forms. No model.

What a block's kind makes:
- instructions, scope: a row for each binding buyer fact (R, S, G, X, C) that cites a unit in the block.
- buyer form: a row for each table row with an ID (M-1, R-07); the facts read from that row are its facts. Other
  facts in the block are rows as above.
- return form: one row for the form. Its fill-in fields are not rows.
- contract: one row, accept the terms or list exceptions, with the terms worth reading under it.
- background: a row for each requirement (R, G, X) in it; nothing says where it is answered.
- evaluation, rules, schedule: no rows.

The same requirement stated twice is one row: a fact whose unit starts with the ID of a form row is merged into that
row (M-1 in the RFP's list and in the buyer's form). A row's key does not depend on the model's wording, so a team's
decision about it survives a re-read: a form row by its ID, any other row by the text of its unit.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from ..domain.records import Rec, is_example, is_replaced, number, recs, strs, text
from ..domain.units import Unit
from .model import BACKGROUND_CODES, FACT_ROW_KINDS, ROW_CODES, Block, Row, compact, split_ref, unit_ref

FORM_ID = re.compile(r"^[A-Z]{1,4}[-.]?\d{1,3}[a-z]?(?:\.\d+)*$")
_LEAD = re.compile(r"([A-Z]{1,4}[-.]?\d{1,3}[a-z]?(?:\.\d+)*)(?![\w-]|\.\d)")  # a form ID at the start of a unit
_TEXT_COLUMNS = ("requirement", "description", "specification", "item", "question", "criterion", "term")
_PRIORITY_COLUMNS = ("priority", "type", "mandatory", "status")


def _cells(unit_text: str) -> list[tuple[str, str]]:
    out = []
    for cell in unit_text.split(" | "):
        name, sep, value = cell.partition(": ")
        out.append((name.strip(), value.strip()) if sep else ("", cell.strip()))
    return out


def form_id(unit: Unit) -> str:
    """The ID in a table row's first cell ("Req ID: M-1"), or ""."""
    if unit.kind != "table_row":
        return ""
    cells = _cells(unit.text)
    value = cells[0][1] if cells else ""
    return value if FORM_ID.match(value) else ""


def _form_text(unit: Unit) -> tuple[str, str]:
    """The requirement and its priority, as the buyer's columns give them."""
    cells = _cells(unit.text)[1:]
    wanted = next((v for n, v in cells if any(c in n.lower() for c in _TEXT_COLUMNS) and v), "")
    prio = next((v for n, v in cells if any(c in n.lower() for c in _PRIORITY_COLUMNS) and v), "")
    body = wanted or " | ".join(f"{n}: {v}" if n else v for n, v in cells)
    return body, prio


def priority_of(words: str, flags: Sequence[str] = ()) -> str:
    low = words.lower()
    if "mandatory" in flags or low.startswith(("mandatory", "required", "must")):
        return "mandatory"
    if "desirable" in flags or low.startswith(("desirable", "optional", "preferred", "should")):
        return "desirable"
    return ""


def _units_of(fact: Rec, buyer: Mapping[int, Mapping[str, Unit]]) -> list[str]:
    """The fact's citations in the buyer's documents, as `d<no>:<unit>`."""
    out = []
    for c in recs(fact, "citations"):
        no = number(c, "doc_no")
        if no in buyer and text(c, "id") in buyer[no]:
            out.append(unit_ref(no, text(c, "id")))
    return list(dict.fromkeys(out))


def _key(block: Block, unit_text: str) -> str:
    """A row's key from its block and the buyer's words, not the model's: it survives a re-read. Two rows with the same
    words in one block are told apart by their order (`#1`)."""
    return f"{block.key}|{hashlib.sha1(compact(unit_text).encode()).hexdigest()[:10]}"


def live_facts(facts: Sequence[Rec]) -> list[Rec]:
    """The facts that may be matrix rows: not deleted, not replaced, not a contradiction, not an example (DECISIONS 3.16)."""
    return [f for f in facts if not f.get("deleted") and not is_replaced(f) and not is_example(f) and text(f, "category") != "Q"]


Units = Mapping[int, Mapping[str, Unit]]  # each buyer document's units by ID


def _form_rows(blocks: Sequence[Block], buyer: Units) -> dict[str, Row]:
    """A row for each table row with an ID in a buyer form, by ID; the first one wins."""
    out: dict[str, Row] = {}
    for b in (b for b in blocks if b.kind == "buyer form"):
        for uid in b.units:
            unit = buyer[b.doc_no][uid]
            fid = form_id(unit)
            if fid and fid not in out:
                body, prio = _form_text(unit)
                out[fid] = Row(f"{b.key.split('|', 1)[0]}|{fid}", b.key, b.doc_no, fid, body, (unit_ref(b.doc_no, uid),),
                               priority=priority_of(prio), origin="form row", page=unit.page, source=unit.text)
    return out


def _yields(block: Block, code: str) -> bool:
    """Whether a fact of this category in this block is a row of its own."""
    if block.kind == "background":
        return code in BACKGROUND_CODES
    return block.kind in FACT_ROW_KINDS and code in ROW_CODES


@dataclass
class _Rows:
    form: dict[str, Row]
    by_block: dict[str, list[Row]]
    terms: dict[str, list[str]] = field(default_factory=dict)
    seen: dict[str, int] = field(default_factory=dict)  # rows so far with the same block and words

    def fact_row(self, block: Block, fact: Rec, *, refs: Sequence[str], buyer: Units) -> None:
        doc, uid = split_ref(refs[0])
        unit = buyer[doc][uid]
        base = _key(block, unit.text)
        n = self.seen.get(base, 0)
        self.seen[base] = n + 1
        self.by_block[block.key].append(Row(
            base + (f"#{n}" if n else ""), block.key, block.doc_no, block.label, text(fact, "text"), tuple(refs),
            (text(fact, "fact_id"),), priority_of(text(fact, "text"), strs(fact, "flags")), "fact", page=unit.page,
            source=unit.text))


def _place_facts(acc: _Rows, blocks: Sequence[Block], facts: Sequence[Rec], *, buyer: Units) -> None:
    """Each binding fact into its form row (a repeat), its contract's terms, or a row of its block."""
    where = {unit_ref(b.doc_no, u): b for b in blocks for u in b.units}
    form_unit = {r.units[0]: fid for fid, r in acc.form.items()}
    for f in live_facts(facts):
        refs = _units_of(f, buyer)
        if not refs or refs[0] not in where or _lead_in(buyer, refs[0]):
            continue
        block, code = where[refs[0]], text(f, "category")
        fid = form_unit.get(refs[0]) or _leading_id(buyer, refs[0], acc.form)
        if fid:
            acc.form[fid] = _merge(acc.form[fid], f, refs=refs)
        elif block.kind == "contract" and code in ROW_CODES:
            acc.terms.setdefault(block.key, []).append(text(f, "text"))
        elif _yields(block, code):
            acc.fact_row(block, f, refs=refs, buyer=buyer)


def build(blocks: Sequence[Block], facts: Sequence[Rec], buyer: Units) -> list[Row]:
    """The rows, in document order."""
    acc = _Rows(_form_rows(blocks, buyer), {b.key: [] for b in blocks})
    _place_facts(acc, blocks, facts, buyer=buyer)
    out: list[Row] = []
    for b in blocks:
        if b.kind == "buyer form":
            out += [r for r in acc.form.values() if r.block == b.key]
        elif b.kind in ("return form", "contract"):
            what = f"Complete and return {b.label}" if b.kind == "return form" else f"Accept {b.label}, or list exceptions"
            out.append(Row(f"{b.key}|{b.kind}", b.key, b.doc_no, b.label, what, tuple(unit_ref(b.doc_no, u) for u in b.units),
                           origin="form" if b.kind == "return form" else "contract", terms=tuple(acc.terms.get(b.key, ())),
                           page=buyer[b.doc_no][b.start].page))
        if b.kind == "contract":
            out += agreements(b, blocks, buyer)
        out += acc.by_block[b.key]
    return out


_AGREEMENT = re.compile(r"\b(?:Attachment|Exhibit|Appendix|Annex|Schedule)\s+(?:[A-Z]|\d+)\b")


def agreements(block: Block, blocks: Sequence[Block], buyer: Units) -> list[Row]:
    """A row for each document a contract block names that is not in the bid ("the contract will be on Attachment
    D"): the proposer must accept it or redline it, and the team cannot see its terms."""
    held = [b.label for b in blocks]
    found: dict[str, list[str]] = {}
    for uid in block.units:
        for name in _AGREEMENT.findall(buyer[block.doc_no][uid].text):
            if not any(re.match(rf"{re.escape(name)}(?![\w])", label, re.I) for label in held):
                found.setdefault(name, []).append(unit_ref(block.doc_no, uid))
    first = buyer[block.doc_no][block.start].page
    return [Row(f"{block.key}|agreement|{name}", block.key, block.doc_no, block.label,
                f"Contract on {name}, or redline it ({name} is not in the bid)", tuple(units), origin="contract",
                page=first) for name, units in found.items()]


def _lead_in(buyer: Units, ref: str) -> bool:
    """A unit that ends in a colon binds nothing of its own: it leads into a list (whose items are the rows) or is the
    label of a field to fill in."""
    doc, uid = split_ref(ref)
    return buyer[doc][uid].text.rstrip().endswith(":")


def _leading_id(buyer: Units, ref: str, form_rows: Mapping[str, Row]) -> str:
    """The form ID a unit starts with ("M-1: Hosting in ..."), when that ID is a row of a buyer form."""
    doc, uid = split_ref(ref)
    m = _LEAD.match(buyer[doc][uid].text.strip())
    return m.group(1) if m and m.group(1) in form_rows else ""


def _merge(row: Row, fact: Rec, *, refs: Sequence[str]) -> Row:
    units = tuple(dict.fromkeys([*row.units, *refs]))
    prio = row.priority or priority_of(text(fact, "text"), strs(fact, "flags"))
    return Row(row.key, row.block, row.doc_no, row.ref, row.text, units, (*row.fact_ids, text(fact, "fact_id")), prio,
               row.origin, row.terms, row.page, row.place, row.answer, row.comment, row.source)


def first_words(block: Block, units: Mapping[str, Unit], n: int = 30) -> str:
    """The start of a block's text after its heading, for the crosswalk's list."""
    words: list[str] = []
    for uid in block.units[:4]:
        words += units[uid].text.split()
    return " ".join(words[:n])


__all__ = ["build", "first_words", "form_id", "live_facts", "priority_of"]
