"""Shared by the outline tests: a small bid (facts in a ledger, a matrix view built by hand) with every case the lists have."""

from __future__ import annotations

from pathlib import Path

from ledger_kit import cite, fact, make_ledger

from fact_extractor.ledger import Ledger
from fact_extractor.matrix import View
from fact_extractor.matrix.model import Block, Part, Place, Row
from fact_extractor.matrix.service import BlockView
from fact_extractor.outline import Scoped, scope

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


def scoped(tmp_path: Path, **kw) -> Scoped:
    ledger, view = make_bid(tmp_path)
    return scope(ledger, view, **kw)
