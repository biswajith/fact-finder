"""Shared by the outline tests: a small bid (facts in a ledger, a matrix view built by hand) with every case the lists have, and a
richer one with a buyer document (its lines and a price form's table), evaluation statements and a due date the team set."""

from __future__ import annotations

from pathlib import Path

from ledger_kit import cite, fact, make_bid as bid_of, make_ledger

from fact_extractor.ledger import Ledger
from fact_extractor.matrix import View
from fact_extractor.matrix.model import Block, Part, Place, Row
from fact_extractor.matrix.service import BlockView
from fact_extractor.store import write_json

TECH = "Volume 1 / 3"
MGMT = "Volume 1 / 4"
PRICE = "Volume 2 / Form P"
CRIT_TECH = "Technical approach (60 points)"
CRIT_PRICE = "Price (40 points)"


def f(fid: str, cat: str, text: str, *, level: int = 1, flags: tuple[str, ...] = ()) -> dict:
    return {**fact(fid, cat, text, [cite("p1.1", 1, text)], flags=list(flags)), "level": level}


def row(key: str, ref: str, text: str, targets: tuple[str, ...], fact_ids: tuple[str, ...] = (), priority: str = "") -> Row:
    return Row(key, "rfp|3. Requirements", 1, ref, text, ("d1:p1.1",), fact_ids, priority, place=Place(targets, "suggested" if targets else ""))


def part(key: str, volume: str, label: str, title: str, *criteria: str) -> Part:
    return Part(key, volume, label, title, "10 pages", 1, "p2.1", criteria)


def block_view(kind: str, targets: tuple[str, ...], label: str = "Attachment") -> BlockView:
    return BlockView(Block(f"rfp|{label}", 1, label, kind, "p9.1", ("p9.1",)), Place(targets, "suggested"), 1, True)


FACTS = [
    f("f_r1", "R", "The system must report positions every 30 seconds", flags=("mandatory",)),
    f("f_r2", "R", "Data must be kept for 7 years"),  # no row holds it
    f("f_r3", "R", "A deleted requirement"),
    f("f_r4", "R", "A requirement a later document replaced", flags=("replaced",)),
    f("f_r5", "R", "A requirement the buyer said on a call", level=2),
    f("f_r6", "R", "A requirement of an excluded row"),
    f("f_g1", "G", "Bidders must hold ISO 27001"),  # inside row r2 as well
    f("f_g2", "G", "A bond must be returned with the bid"),  # no row
    f("f_g3", "G", "A deleted gate"),
    f("f_x1", "X", "A bid over budget is disqualified"),
    f("f_d1", "D", "Bids are due March 3"),
]


def bid_view() -> View:
    """Two volumes: Volume 1 has two sections, Volume 2 a form."""
    parts = [part(TECH, "Volume 1", "3", "Technical", CRIT_TECH, CRIT_PRICE), part(MGMT, "Volume 1", "4", "Management", CRIT_TECH),
             part(PRICE, "Volume 2", "Form P", "Price form", CRIT_PRICE)]
    rows = [row("r1", "R-1", "Report positions", (TECH, MGMT), ("f_r1",), "mandatory"),
            row("r2", "R-2", "Hold ISO 27001", (TECH,), ("f_g1",)),
            row("r3", "R-3", "Price every item", ("volume:Volume 2",)),
            row("r4", "R-4", "Write in English", ("whole",))]
    outside = [row("r5", "R-5", "Ship by sea", ("none",))]
    unplaced = [row("r6", "R-6", "Train staff", ())]
    excluded = [row("r7", "R-7", "Not ours", (TECH,), ("f_r6",))]
    blocks = [block_view("scope", (TECH,), "3. Requirements"), block_view("return form", (PRICE,), "Form P")]
    return View([], parts, blocks, rows, outside, unplaced, excluded, [], 0, 0, [])


def make_bid(tmp_path: Path, facts: list[dict] | None = None) -> tuple[Ledger, View]:
    ledger = make_ledger(tmp_path, facts if facts is not None else FACTS)
    ledger.delete("f_r3")
    ledger.delete("f_g3")
    return ledger, bid_view()


def unit(uid: str, kind: str, section: str, text: str) -> dict:
    return {"id": uid, "kind": kind, "section": section, "page": int(uid[1]), "text": text}


RICH_UNITS = [
    unit("p2.1", "heading", "3. Technical", "3. Technical response"),
    unit("p2.2", "paragraph", "3. Technical", "Describe how positions are reported and how long data is kept."),
    unit("p3.1", "heading", "4. Management", "4. Management"),
    unit("p3.2", "paragraph", "4. Management", "Explain how the service is run, staffed and reported on each month."),
    unit("p4.1", "heading", "Form P", "Form P Price form"),
    unit("p4.2", "paragraph", "Form P", "Complete Form P with a price for every line item of the service."),
    unit("p4.t1r1", "table_row", "Form P", "Item | Unit price | Quantity"),
    unit("p4.t1r2", "table_row", "Form P", "Position tracking | | 12 months"),
    unit("p4.t1r3", "table_row", "Form P", "Data retention | | 7 years"),
]
RICH_FACTS = [*FACTS,
              f("f_e1", "E", "The technical response is scored for how positions are reported (60 points)"),
              f("f_e2", "E", "The whole response is scored for clarity and brevity (10 points)"),
              {**f("f_d2", "D", "Proposals are due 3 March 2027"), "key": "proposal.due", "value": "3 March 2027"}]
TEAM_DUE = "10 March 2027 at noon"


def rich_view() -> View:
    """The view of `bid_view` with each part cited at its own line of the buyer's document."""
    parts = [Part(TECH, "Volume 1", "3", "Technical", "10 pages", 1, "p2.1", (CRIT_TECH,)),
             Part(MGMT, "Volume 1", "4", "Management", "", 1, "p3.1", (CRIT_TECH,)),
             Part(PRICE, "Volume 2", "Form P", "Price form", "", 1, "p4.1", (CRIT_PRICE,))]
    v = bid_view()
    return View([], parts, v.blocks, v.rows, v.outside, v.unplaced, v.excluded, [], 0, 0, [])


def make_rich_bid(tmp_path: Path) -> tuple[Ledger, View]:
    """One buyer document (the RFP, with its lines and the table of its price form), two evaluation statements, and a due date the
    team moved from the RFP's."""
    doc = {"no": 1, "doc_id": "doc", "file": "rfp.pdf", "file_name": "rfp.pdf", "sha256": "x", "playbook": "rfp", "result": "r1",
           "status": "extracted", "label": "RFP"}
    bid = bid_of(tmp_path, RICH_FACTS, documents=[doc])
    write_json(bid.layout.result("doc", "r1").units, RICH_UNITS)
    ledger = Ledger(bid)
    ledger.delete("f_r3")
    ledger.delete("f_g3")
    ledger.set_value("proposal.due", TEAM_DUE, source="chat", reason="the team agreed a later date with the buyer")
    return ledger, rich_view()
