"""What the chat knows of where a sentence sits: the contents page of the bid, and the place of a list item or table row.

Pure code over the maps of the bid's documents (`structure`) and what the matrix step stored of each block: no model, no search.
The contents page is static for a bid, so it is sent once after the system prompt and the API caches it with it (DECISIONS 13.4). `Places` is built once a turn and says, for
a fact cited at a list item or a table row, which one it is of how many, and what else is in its list.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field

from ..bid.stored import units_by_no
from ..domain.records import Rec, recs, text
from ..domain.units import Unit
from ..ledger import Ledger
from ..matrix import Block, MatrixService, Part
from ..matrix.purposes import NAMES_PARTS, SEP, block_of, names_parts
from ..structure import DocumentMap, Section, bid_maps, build_map
from ..text import clip
from .points import DocInfo, Documents, doc_name, doc_no

MAX_SECTIONS = 150  # a bid with more sections than this shows only the top two levels
TOP_LEVELS = 2
NO_HEADING = "(no heading)"

HEADER = "The documents' sections, in order. Read a whole section with search and section=<its title>."


def maps_of(ledger: Ledger) -> dict[int, DocumentMap]:
    """The maps of the bid's read documents; none when the bid has no manifest."""
    try:
        return bid_maps(ledger.bid)
    except (OSError, ValueError):
        return {}


@dataclass(frozen=True)
class DocPurposes:
    """What the matrix step found a document's blocks to be for: its blocks, the parts of the proposal it names, and for each
    block of a document with no headings what the map says its units hold."""

    blocks: tuple[Block, ...]
    parts: tuple[Part, ...]
    holds: Mapping[str, str] = field(default_factory=dict)


def purposes_of(ledger: Ledger, maps: Mapping[int, DocumentMap]) -> dict[int, DocPurposes]:
    """The purposes of each document of the bid whose BLOCKS answer is current; none when none is stored (the page is then
    the map alone)."""
    bid = ledger.bid
    if not MatrixService.stored(bid).get("docs"):
        return {}
    units = units_by_no(bid)
    out: dict[int, DocPurposes] = {}
    for no, (blocks, parts) in MatrixService.purposes_of(bid).items():
        if no not in maps:
            continue
        holds: dict[str, str] = {}
        if not _has_headings(maps[no]):
            by_id: dict[str, Unit] = {u.id: u for u in units(no)}
            holds = {b.key: build_map([by_id[u] for u in b.units if u in by_id]).sections[0].description for b in blocks if b.units}
        out[no] = DocPurposes(tuple(blocks), tuple(parts), holds)
    return out


def _has_headings(m: DocumentMap) -> bool:
    return any(s.heading for s in m.sections)


def section_name(s: Section) -> str:
    """A section as the contents names it: `3.17 Proposal Format`; "" for the units before the first heading."""
    return f"{s.number} {s.title}".strip()


def _pages(s: Section) -> str:
    return f"p{s.first_page}" if s.first_page == s.last_page else f"p{s.first_page}–{s.last_page}"


def _line(s: Section, purposes: DocPurposes | None = None) -> str:
    indent = "  " * max(s.level - 1, 0)
    line = f"{indent}{section_name(s) or NO_HEADING} · {_pages(s)} · {s.description}"
    if purposes is None:
        return line
    block = block_of(purposes.blocks, s.heading or s.units[0])
    said = [*([block.kind] if block is not None else []), *([NAMES_PARTS] if names_parts(s.units, purposes.parts) else [])]
    return SEP.join([line, *said])


def _block_lines(purposes: DocPurposes) -> list[str]:
    """A document with no headings: one line per block, `label · kind · what its units hold`, and that it names the
    proposal's parts when a PART line cites one of its units."""
    return [SEP.join([b.label, b.kind, purposes.holds.get(b.key, ""), *([NAMES_PARTS] if names_parts(b.units, purposes.parts) else [])])
            for b in purposes.blocks]


def _document(no: int, doc: DocInfo | None) -> str:
    return doc_name(no, doc.playbook) + f" · {doc.file_name}" if doc is not None else f"d{no}"


def contents_text(maps: Mapping[int, DocumentMap], documents: Documents, purposes: Mapping[int, DocPurposes] | None = None) -> str:
    """The contents page: per document a header line, then one line per section (indented by level, number and title, pages,
    what it holds), and when the matrix step found what the document's blocks are for, the kind of the block each heading starts
    or sits in, and that it names the proposal's parts when a PART line cites one of its units; a document with no headings
    lists its blocks instead. A bid with more than MAX_SECTIONS sections in all shows levels 1 and 2 only. "" when no document
    has a map."""
    if not maps:
        return ""
    purposes = purposes or {}
    top = sum(len(m.sections) for m in maps.values()) > MAX_SECTIONS
    lines = [HEADER]
    cut = 0
    for no in sorted(maps):
        lines.append(_document(no, documents.get(no)))
        mine = purposes.get(no)
        if mine is not None and mine.blocks and not _has_headings(maps[no]):
            lines += _block_lines(mine)
            continue
        shown = [s for s in maps[no].sections if not top or s.level <= TOP_LEVELS]
        cut += len(maps[no].sections) - len(shown)
        lines += [_line(s, mine) for s in shown]
    if cut:
        lines.append(f"({cut} deeper sections are not listed.)")
    return "\n".join(lines)


# --- where a list item or a table row is --------------------------------------------------------------------


@dataclass(frozen=True)
class Place:
    """Where a unit sits: `where` in words (`item 3 of 10 in 3.17 Proposal Format`), and for a list item the unit IDs of all
    the items of its list in order and its own index among them."""

    where: str
    items: tuple[str, ...] = ()
    index: int = 0


@dataclass(frozen=True)
class Places:
    """The place of every list item and table row of the bid, by (document number, unit ID)."""

    at: Mapping[tuple[int, str], Place] = field(default_factory=dict)


def _in(name: str) -> str:
    return f" in {name}" if name else ""


def _of_list(no: int, ids: tuple[str, ...], name: str) -> dict[tuple[int, str], Place]:
    return {(no, uid): Place(f"item {i} of {len(ids)}{_in(name)}", ids, i - 1) for i, uid in enumerate(ids, start=1)}


def _of_table(no: int, rows: tuple[str, ...], name: str) -> dict[tuple[int, str], Place]:
    return {(no, uid): Place(f"row {i} of {len(rows)}{_in(name)}") for i, uid in enumerate(rows, start=1)}


def _places_of_document(no: int, m: DocumentMap) -> dict[tuple[int, str], Place]:
    names = {s.heading: section_name(s) for s in m.sections}
    out: dict[tuple[int, str], Place] = {}
    for s in m.sections:
        for block in s.lists:
            out.update(_of_list(no, tuple(i.id for i in block.items), section_name(s)))
    for t in m.tables:
        out.update(_of_table(no, t.rows, names.get(t.section, "")))
    return out


def places_of(maps: Mapping[int, DocumentMap]) -> Places:
    """The places of the bid's list items and table rows."""
    at: dict[tuple[int, str], Place] = {}
    for no, m in maps.items():
        at.update(_places_of_document(no, m))
    return Places(at)


# --- the facts that go with a place ------------------------------------------------------------------------

MAX_LIST_ITEMS = 15
ITEM_TEXT_CHARS = 110


def unit_key(f: Rec) -> tuple[int, str]:
    """The document number and unit ID a fact was first cited at; (0, "") for a fact with no citation."""
    cites = recs(f, "citations")
    if not cites:
        return 0, ""
    return doc_no(cites[0]) or doc_no(f), text(cites[0], "id")


def facts_by_unit(facts: Iterable[Rec]) -> dict[tuple[int, str], Rec]:
    """The facts by the unit each was first cited at (the first one, when several are)."""
    out: dict[tuple[int, str], Rec] = {}
    for f in facts:
        out.setdefault(unit_key(f), f)
    return out


def where_of(places: Places, f: Rec) -> str:
    """`item 3 of 10 in 3.17 Proposal Format` or `row 4 of 9 in ...` when the fact is cited at a list item or table row; else ""."""
    place = places.at.get(unit_key(f))
    return place.where if place is not None else ""


def _item_row(f: Rec, sent: set[str]) -> Rec:
    fid = text(f, "fact_id")
    return {"fact_id": fid, "sent_before": True} if fid in sent else {"fact_id": fid, "text": clip(text(f, "text"), ITEM_TEXT_CHARS)}


def list_items(places: Places, f: Rec, *, by_unit: Mapping[tuple[int, str], Rec], sent: set[str], here: frozenset[str] = frozenset()) -> Rec:
    """The other items of the list a fact is an item of, as facts of any category: `list_items` (ID and short text, a fact sent
    before as its ID with `sent_before`; in list order, the MAX_LIST_ITEMS nearest when the list is longer) and
    `more_list_items`. The facts in `here` (the other hits of the same result) are left out: the result holds them in full.
    Empty when the fact is not a list item, or no other item has a fact."""
    no, uid = unit_key(f)
    place = places.at.get((no, uid))
    if place is None or not place.items:
        return {}
    others = [(i, g) for i, u in enumerate(place.items) if i != place.index and (g := by_unit.get((no, u))) is not None
              and text(g, "fact_id") not in here]
    nearest = sorted(sorted(others, key=lambda t: abs(t[0] - place.index))[:MAX_LIST_ITEMS], key=lambda t: t[0])
    out: Rec = {}
    if nearest:
        out["list_items"] = [_item_row(g, sent) for _, g in nearest]
    if len(others) > MAX_LIST_ITEMS:
        out["more_list_items"] = len(others) - MAX_LIST_ITEMS
    return out


def place_parts(places: Places, facts: Iterable[Rec], *, sent: set[str], here: frozenset[str] = frozenset()) -> Callable[[Rec], Rec]:
    """For a fact read in full: its `where` and its `list_items`, the keys that are empty left out. `here` are the facts read
    in the same call."""
    by_unit = facts_by_unit(facts)

    def parts(f: Rec) -> Rec:
        out: Rec = {}
        where = where_of(places, f)
        if where:
            out["where"] = where
        return {**out, **list_items(places, f, by_unit=by_unit, sent=sent, here=here)}
    return parts
