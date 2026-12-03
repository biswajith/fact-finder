"""The team's decisions about the matrix, checked against the matrix as it is before any is written: the page and the chat
both go through `decide`. Each decision is one ledger entry (op `matrix`), so each is undone on its own on the Changes page."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from ..domain.records import Rec, strs, text
from ..domain.types import Json
from ..ledger import BadRequest, Ledger
from .model import ANSWERS, NONE, Row, place_list
from .service import MatrixService, View


def all_rows(v: View) -> list[Row]:
    """Every row, wherever it stands: in the matrix, outside the proposal, without a place, not a requirement."""
    return [*v.rows, *v.outside, *v.unplaced, *v.excluded]


def _check_answer(d: Mapping[str, Json]) -> None:
    if text(d, "what") == "answer" and text(d, "answer") not in (*ANSWERS, ""):
        raise BadRequest(f"answer must be one of {', '.join(ANSWERS)}, or empty to clear it")


def _check(d: Mapping[str, Json], v: View) -> None:
    what, key, targets = text(d, "what"), text(d, "key"), strs(d, "targets")
    known = {t for _, t, _ in place_list(v.parts)}
    bad = [t for t in targets if t not in known]
    if bad:
        raise BadRequest(f"no place {', '.join(bad)}; places: {', '.join(known)}")
    if NONE in targets and len(targets) > 1:
        raise BadRequest("a row answered nowhere in the proposal has no other place")
    if what == "block" and key not in {b.block.key for b in v.blocks}:
        raise BadRequest(f"no block {key}")
    if what != "block" and key not in {r.key for r in all_rows(v)}:
        raise BadRequest(f"no row {key}")
    _check_answer(d)
    if what in ("block", "row") and not targets:
        raise BadRequest("placing needs targets: the places, or [\"none\"] for none")


def _label(key: str, v: View) -> str:
    """A name for the Changes page: the block's label, or the row's reference and the start of its text."""
    block = next((b.block.label for b in v.blocks if b.block.key == key), None)
    if block is not None:
        return block
    return next((f"{r.ref}: {r.text[:60]}" for r in all_rows(v) if r.key == key), "")


def decide(svc: MatrixService, ledger: Ledger, decisions: Sequence[Mapping[str, Json]], *, source: str,
           reason: str = "") -> View:
    """Write the decisions once every one of them is known to be right (none is written otherwise); the matrix after."""
    v = svc.view(ledger)
    for d in decisions:
        _check(d, v)
    for d in decisions:
        fields: Rec = {**d, "label": _label(text(d, "key"), v)}
        ledger.decide_matrix(fields, source=source, reason=reason)
    return svc.view(ledger)
