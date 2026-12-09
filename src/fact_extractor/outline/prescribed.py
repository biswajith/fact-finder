"""Step 1b of the outline: the parts the buyer prescribes for the response.

Either the reading of the buyer's documents already named them (`found_from_reading`, no model), or a model is shown every line of
the buyer's documents (`find_input`) and its answer is checked (`check_found`). `prescribed_parts` gives the parts with the P labels
the later steps use.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence

from ..bid.manifest import BidDocument
from ..domain.records import Rec, items, text
from ..domain.types import Json
from ..matrix.model import Part
from .gather import one_line

PART_KINDS = ("section", "form", "attachment", "table")
FILE_KINDS = PART_KINDS[1:]  # what the buyer wants back: a form, an attachment or a table


def find_input(buyer_docs: Sequence[BidDocument], units_by_doc: Mapping[int, Sequence[Rec]]) -> str:
    """Every unit of every buyer document, in stored order, one line each: ref | kind | text."""
    out = ["THE BUYER'S DOCUMENTS, every line in order (ref | kind | text). A line of kind heading starts a section."]
    for d in buyer_docs:
        out.append(f"== document {d.no}: {d.label or d.doc_id} ({d.playbook})")
        out += [f"d{d.no}:{u['id']} | {u.get('kind', '')} | {one_line(text(u, 'text'))}" for u in units_by_doc.get(d.no, [])]
    return "\n".join(out)


def _check_overall(pres: Json, parts: Json) -> list[str]:
    """The verdict and the list of parts: a verdict of yes or partly needs parts, no needs none."""
    problems: list[str] = []
    if pres not in ("yes", "partly", "no"):
        problems.append(f"prescribed {pres!r} is not yes, partly or no")
    if not isinstance(parts, list):
        problems.append("parts is not a list")
        return problems
    if pres in ("yes", "partly") and not parts:
        problems.append(f"prescribed is {pres} but parts is empty")
    if pres == "no" and parts:
        problems.append("prescribed is no but parts is not empty")
    return problems


def _check_part(i: int, p: Json, unit_refs: Collection[str]) -> list[str]:
    if not isinstance(p, dict):
        return [f"part {i} is not an object"]
    problems: list[str] = []
    title = p.get("title")
    name = f'part {i} "{title}"' if isinstance(title, str) and title.strip() else f"part {i}"
    if not isinstance(title, str) or not title.strip():
        problems.append(f"part {i} has no title")
    if p.get("kind") not in PART_KINDS:
        problems.append(f"{name}: kind {p.get('kind')!r} is not one of {PART_KINDS}")
    cites = p.get("cite")
    if not isinstance(cites, list) or not cites or any(not isinstance(c, str) for c in cites):
        return [*problems, f"{name}: no cite (a list of refs is needed)"]
    return [*problems, *(f"{name}: cite {c} is not a line you were given" for c in cites if c not in unit_refs)]


def check_found(a: Json, unit_refs: Collection[str]) -> list[str]:
    """Strict check of the find step's answer. Returns the list of problems; nothing is repaired."""
    if not isinstance(a, dict):
        return ["the answer is not a JSON object"]
    pres, parts = a.get("prescribed"), a.get("parts")
    problems = _check_overall(pres, parts)
    if not isinstance(parts, list):
        return problems
    for i, p in enumerate(parts, 1):
        problems += _check_part(i, p, unit_refs)
    return problems


def buyers_words(p: Part, units_by_doc: Mapping[int, Sequence[Rec]]) -> str:
    """The buyer's own words for a prescribed item, in one line (at most 900 characters): a table row alone; otherwise its cited unit,
    then the units directly under it (up to the next list item, table row or heading; at most 6 units)."""
    units = units_by_doc.get(p.doc_no) or []
    at = next((i for i, u in enumerate(units) if u["id"] == p.cite), None)
    if at is None:
        return ""
    if units[at].get("kind") == "table_row":  # a row stands alone: the rows after it are other items
        return one_line(text(units[at], "text"))[:900]
    got = [text(units[at], "text")]
    for u in units[at + 1:at + 6]:
        if u.get("kind") in ("list_item", "heading", "table_row"):
            break
        got.append(text(u, "text"))
    return one_line(" ".join(got))[:900]


def found_from_reading(view_parts: Sequence[Part], units_by_doc: Mapping[int, Sequence[Rec]]) -> Rec:
    """The find step's answer shape, made from the parts the reading of the buyer's documents already named (no model)."""
    parts: list[Json] = [
        {"title": (f"{p.label} {p.title}" if p.title and p.title not in p.label else p.label), "kind": "not said",
         "contains": buyers_words(p, units_by_doc), "answers": "", "group": p.volume, "limit": p.limit, "cite": [f"d{p.doc_no}:{p.cite}"]}
        for p in view_parts]
    return {"prescribed": "yes", "why": "the reading of the buyer's documents names these parts of the proposal",
            "order_rule": "", "from_reading": True, "parts": parts}


def prescribed_parts(found: Rec | None) -> list[tuple[str, Rec]]:
    """The parts of a found outline that is usable, with their P labels: [(label, part)]."""
    parts = items(found, "parts") if isinstance(found, dict) else []
    return [(f"P{n}", p) for n, p in enumerate(parts, 1) if isinstance(p, dict)]
