"""A stored result's units (`units.json`): written when the document is cut, read to rebuild the tagged document
without cutting the source file again."""

from __future__ import annotations

from ..domain.records import Rec, number, rec_list, text
from ..domain.types import DocId, Json, Kind, UnitId
from ..domain.units import BBox, Document, Tagged, Unit
from ..read.tag import tag
from .fs import read_json_or
from .layout import ResultPaths

_KINDS: tuple[Kind, ...] = ("sentence", "heading", "table_row", "list_item", "picture", "reading")


def unit_rows(doc: Tagged) -> list[Json]:
    """Every unit of `doc` in document order, as `units.json` holds them."""
    rows: list[Json] = []
    for u in doc.anchors.values():
        bbox: Json = [float(x) for x in u.bbox] if u.bbox else None
        row: dict[str, Json] = {"id": u.id, "kind": u.kind, "text": u.text, "page": u.page, "page_label": u.page_label,
                                "section": u.section, "bbox": bbox, "speaker": u.speaker, "side": u.side}
        if u.ref:  # only a Word picture has one: older files and text units stay as they were
            row["ref"] = u.ref
        rows.append(row)
    return rows


def _bbox(row: Rec) -> BBox | None:
    raw = row.get("bbox")
    if isinstance(raw, list) and len(raw) == 4 and all(isinstance(x, (int, float)) for x in raw):
        a, b, c, d = (float(x) for x in raw if isinstance(x, (int, float)))
        return (a, b, c, d)
    return None


def _unit(row: Rec) -> Unit | None:
    kind = next((k for k in _KINDS if k == row.get("kind")), None)
    uid = text(row, "id")
    if kind is None or not uid:
        return None
    return Unit(UnitId(uid), kind, text(row, "text"), number(row, "page"), text(row, "page_label"), text(row, "section"),
                _bbox(row), text(row, "speaker"), text(row, "side"), text(row, "ref"))


def tagged_from_rows(rows: Json, doc_id: str, pages: int = 0) -> Tagged | None:
    """The tagged document of `units.json`'s rows; None when there are none to read."""
    units = tuple(u for r in rec_list(rows) if (u := _unit(r)) is not None)
    if not units:
        return None
    return tag(Document(DocId(doc_id), units, pages or max(u.page for u in units)))


def load_tagged(paths: ResultPaths, doc_id: str) -> Tagged | None:
    """The tagged document of a stored result, rebuilt from `units.json`; None when it has none."""
    meta = read_json_or(paths.meta, {})
    pages = number(meta, "pages") if isinstance(meta, dict) else 0
    return tagged_from_rows(read_json_or(paths.units, []), doc_id, pages)
