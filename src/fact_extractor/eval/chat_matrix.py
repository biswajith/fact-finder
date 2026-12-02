"""The compliance matrix in the chat eval: the rows a case names, and what the conversation did to them.

A row is named by the buyer's ID (`ref: R-07`), a piece of its text (`text: "Graphics and tables count"`), or both; the
two together must match exactly one row. An expected row says what it must end as: `places` (pieces of the place words,
each matched by one place and every place by one piece, so the list is the whole set), `status`, `answer`, `comment`
(patterns) and `excluded`. Always checked: no row is changed unless the case names it. No model call.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from ..domain.ledger import live_entries
from ..domain.records import Rec, flag, recs, strs, sub, text
from ..domain.types import Json
from ..ledger import Ledger
from ..llm import Scripted
from ..matrix import MatrixService, Row, View, target_label
from ..matrix.decide import all_rows


class CaseError(ValueError):
    """The cases file is wrong, or names a fact or matrix row the bid does not have (or more than one)."""


def matrix_view(ledger: Ledger) -> View:
    return MatrixService(Scripted()).view(ledger)


def locate_row(rows: Sequence[Row], where: Rec, case_id: str = "") -> str:
    """The key of the one row whose reference is `ref` and whose text holds `text` (case ignored)."""
    ref, piece = text(where, "ref"), text(where, "text").lower()
    if not ref and not piece:
        raise CaseError(f"{case_id}: a matrix row is named by ref, text or both, not {dict(where)!r}")
    found = [r.key for r in rows if (not ref or r.ref == ref) and piece in f"{r.text}\n{r.source}".lower()]
    if len(found) != 1:
        raise CaseError(f"{case_id}: {len(found)} matrix rows match {dict(where)!r}; it must be exactly one")
    return found[0]


def resolve_rows(expected: Sequence[Rec], rows: Sequence[Row], case_id: str = "") -> list[Json]:
    """The expected rows, each with its key."""
    return [{**w, "key": locate_row(rows, w, case_id)} for w in expected]


def _name(w: Rec) -> str:
    return text(w, "ref") or text(w, "text")[:40]


def _place_failures(w: Rec, r: Row, v: View) -> list[str]:
    words = [target_label(t, v.parts) for t in r.place.targets]
    pieces = strs(w, "places")
    out = [f"{_name(w)} is not placed in /{p}/ ({'; '.join(words)})" for p in pieces
           if not any(re.search(p, x, re.I) for x in words)]
    out += [f"{_name(w)} is also placed in {x}" for x in words if not any(re.search(p, x, re.I) for p in pieces)]
    return out


def _row_failures(w: Rec, r: Row, v: View) -> list[str]:
    """What is wrong with one expected row."""
    out = _place_failures(w, r, v) if "places" in w else []
    if text(w, "status") and r.place.status != text(w, "status"):
        out.append(f"{_name(w)} is {r.place.status or 'not placed'}, not {text(w, 'status')}")
    if "answer" in w and r.answer != text(w, "answer"):
        out.append(f"{_name(w)} is answered {r.answer or 'nothing'}, not {text(w, 'answer')}")
    out += [f"{_name(w)}'s comment does not say /{p}/" for p in strs(w, "comment") if not re.search(p, r.comment, re.I)]
    if "excluded" in w and (r in v.excluded) != flag(w, "excluded"):
        out.append(f"{_name(w)} is {'still' if r in v.excluded else 'not'} marked not a requirement")
    return out


def check_matrix(expect: Rec, ledger: Ledger) -> list[str]:
    """The matrix checks that failed: an expected row not changed or ending wrong, and a row changed that no case asked for."""
    decided = [sub(e, "fields") for e in live_entries(ledger.log()) if e.get("op") == "matrix"]
    changed = {text(f, "key"): text(f, "label") for f in decided}
    wanted = recs(expect, "matrix")
    if not changed and not wanted:
        return []
    v = matrix_view(ledger)
    rows = {r.key: r for r in all_rows(v)}
    failed: list[str] = []
    for w in wanted:
        key = text(w, "key")
        if key not in changed:
            failed.append(f"did not change matrix row {_name(w)}")
        elif key in rows:
            failed += _row_failures(w, rows[key], v)
    named = {text(w, "key") for w in wanted}
    failed += [f"changed matrix row {label or key}, which was not asked for" for key, label in changed.items() if key not in named]
    return failed
