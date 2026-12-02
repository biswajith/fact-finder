"""The fact records the ledger shows: every field the app reads present, and the order of a bid's facts."""

from __future__ import annotations

import re
from collections.abc import Sequence

from ..domain.records import Rec, as_list, items, number, rec_list, recs, text
from ..domain.types import Json

_ID = re.compile(r"^p(\d+)\.(?:(\d+)|h(\d+)|t(\d+)r(\d+)|f(\d+)(?:\.(\d+))?)$")
_FAR = 10**9


def _int(value: Json) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def _citation(c: Rec, r: Rec) -> Rec:
    page = c.get("page")
    bbox = c.get("bbox")
    return {
        "doc_id": text(c, "doc_id") or text(r, "doc_id"),
        "doc_no": _int(c.get("doc_no") or r.get("doc_no")),
        "id": str(c.get("id", "")),
        "page": page if isinstance(page, int) else None,
        "page_label": str(c.get("page_label") or (page if page is not None else "")),
        "section": text(c, "section"),
        "text": text(c, "text"),
        "bbox": bbox or None,
        "speaker": text(c, "speaker"),
        "side": text(c, "side"),
        "level": _int(c.get("level")),
        "visibility": text(c, "visibility") or "external",
    }


def normalize(records: Sequence[Rec]) -> list[Rec]:
    """Give every record every field the app reads, with an empty value where it has none (user-added facts, `also` =
    null, test fixtures), so the rest of the app can index them directly. `source_call` is the extraction call that made
    the fact (`origin` in a stored result)."""
    out: list[Rec] = []
    for i, r in enumerate(records):
        row: Rec = {
            **r,
            "fact_id": text(r, "fact_id") or str(i + 1),
            "category": r["category"],
            "text": r["text"],
            "citations": as_list([_citation(c, r) for c in rec_list(r.get("citations"))]),
            "flags": items(r, "flags"),
            "status": text(r, "status") or "valid",
            "note": text(r, "note"),
            "source_call": text(r, "origin") or text(r, "source_call"),
            "problems": items(r, "problems"),
            "conflicts": items(r, "conflicts"),
            "unresolved_ids": items(r, "unresolved_ids"),
            "doc_id": text(r, "doc_id"),
            "run_id": text(r, "run_id"),
            "votes": items(r, "votes"),
            "agreement": text(r, "agreement"),
            "also": text(r, "also"),
            "text_from": text(r, "text_from"),
            "group_id": text(r, "group_id"),
            "group_kind": text(r, "group_kind"),
            "group_title": text(r, "group_title"),
        }
        out.append(row)
    return out


def id_position(cid: str) -> tuple[int, int, int, int, str]:
    """Sort key of a source ID: page, number, then plain sentences before headings, table rows and pictures (a picture's
    reading lines after it) of the same number. Unknown shapes sort last."""
    m = _ID.match(cid)
    if not m:
        return (_FAR, _FAR, 9, 0, cid)
    page = int(m.group(1))
    if m.group(2):
        return (page, int(m.group(2)), 0, 0, "")
    if m.group(3):
        return (page, int(m.group(3)), 1, 0, "")
    if m.group(6):
        return (page, int(m.group(6)), 3, int(m.group(7) or 0), "")
    return (page, int(m.group(4)), 2, int(m.group(5)), "")


def document_order(records: Sequence[Rec]) -> list[Rec]:
    """By first citation: page, then position in the ID. Facts without citations go last. In a bid the document comes
    first, in the order the documents appear on `records`; a record with no `doc_no` sorts as it always did."""
    place: dict[int, int] = {}
    for r in records:
        if r.get("doc_no"):
            place.setdefault(number(r, "doc_no"), len(place) + 1)

    def key(r: Rec) -> tuple[int, int, tuple[int, int, int, int, str]]:
        doc = place.get(number(r, "doc_no"), 0)
        cites = recs(r, "citations")
        if not cites:
            return (doc, _FAR, (_FAR, _FAR, 9, 0, ""))
        page = cites[0].get("page")
        return (doc, page if isinstance(page, int) and page else _FAR, id_position(text(cites[0], "id")))

    return sorted(records, key=key)
