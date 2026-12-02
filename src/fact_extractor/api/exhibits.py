"""What the pages show besides text (DECISIONS 1.17): a picture of a document, a document's pictures with their
readings, the whole table a row belongs to, and the pictures and tables an Overview row's facts come from.

Everything here is worked out from the stored units and the facts' citations: no model call, nothing stored. A picture
is taken again from the uploaded file (`read/pictures.py`).
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Callable, Sequence
from typing import Literal

from fastapi import APIRouter
from fastapi.responses import Response

from ..bid.manifest import Bid, BidDocument
from ..bid.stored import stored_of
from ..domain.records import Rec, number, recs, text
from ..domain import tables
from ..domain.units import Unit, kind_of_id, picture_of
from ..extract.pictures import label_parts
from ..ledger import NotFound
from ..read.pictures import picture_image
from .deps import BidDep, Svc
from .documents import find
from .services import Services
from .wire import PictureLineView, PicturesView, PictureView, TableRowView, TableView

router = APIRouter()
PICTURE_FILE = re.compile(r"^(p\d+\.f\d+)(?:\.\d+)?\.png$")
_MAGIC = ((b"\x89PNG", "image/png"), (b"\xff\xd8", "image/jpeg"), (b"GIF8", "image/gif"), (b"RIFF", "image/webp"))
PictureState = Literal["read", "set_aside", "not_read"]


def units_of(svc: Services, d: BidDocument) -> list[Unit]:
    """The stored units of a read document, in document order; NotFound for one not read."""
    stored = stored_of(svc.layout, d)
    tagged = stored.tagged() if stored is not None else None
    if tagged is None:
        raise NotFound(f"document {d.no} has not been read")
    return list(tagged.anchors.values())


def _unit(units: Sequence[Unit], uid: str) -> Unit:
    found = next((u for u in units if u.id == uid), None)
    if found is None:
        raise NotFound(f"no unit {uid}")
    return found


# --- pictures ---------------------------------------------------------------------------


def _mime(image: bytes) -> str:
    return next((m for magic, m in _MAGIC if image.startswith(magic)), "application/octet-stream")


@router.get("/api/bids/{bid}/documents/{no}/pictures/{picture_file}")
async def picture(bid: BidDep, svc: Svc, *, no: int, picture_file: str) -> Response:
    """A picture of the document (`p4.f1.png`; a reading's ID gives its picture), taken from the uploaded file."""
    m = PICTURE_FILE.match(picture_file)
    if m is None:
        raise NotFound("no such picture")
    d = find(bid, no)
    unit = _unit(units_of(svc, d), m.group(1))
    path = bid.paths.file(d.file)
    key = (str(path), path.stat().st_mtime_ns, -1, unit.id)
    image = svc.pages.get(key)
    if image is None:
        got = await asyncio.to_thread(picture_image, bid.data(d), d.file_name, unit)
        if got is None:
            raise NotFound("this picture cannot be shown")
        image = got[0]
        svc.pages.put(key, image)
    return Response(image, media_type=_mime(image), headers={"Cache-Control": "private, max-age=3600"})


def picture_views(units: Sequence[Unit]) -> list[PictureView]:
    """Every picture of a document with its reading: read (with lines), set aside (read, no information), or not read."""
    out = []
    for u in units:
        if u.kind != "picture":
            continue
        parts = label_parts(u.text)
        lines = [PictureLineView(id=r.id, text=r.text) for r in units if r.kind == "reading" and picture_of(r.id) == u.id]
        state: PictureState = "read" if parts and lines else "set_aside" if parts else "not_read"
        kind, title = parts or ("", "")
        out.append(PictureView(id=u.id, page=u.page, page_label=u.page_label, section=u.section, state=state,
                               kind=kind, title=title, lines=lines))
    return out


@router.get("/api/bids/{bid}/documents/{no}/pictures")
async def pictures(bid: BidDep, svc: Svc, *, no: int) -> PicturesView:
    """The document's pictures and what the model read off each."""
    return PicturesView(pictures=picture_views(units_of(svc, find(bid, no))))


# --- tables ---------------------------------------------------------------------------


def table_around(units: Sequence[Unit], uid: str) -> list[Unit]:
    """The rows of the table the row `uid` is in (`domain.tables`); NotFound when it is not a table row."""
    try:
        return tables.table_around(units, uid)
    except ValueError as e:
        raise NotFound(str(e)) from e


def table_view(units: Sequence[Unit], uid: str) -> TableView:
    try:
        t = tables.whole_table(units, uid)
    except ValueError as e:
        raise NotFound(str(e)) from e
    rows = [TableRowView(id=r.id, page=r.page, cells=c) for r, c in zip(t.rows, t.cells)]
    return TableView(caption=t.caption, header=t.header, rows=rows, pages=t.pages)


@router.get("/api/bids/{bid}/documents/{no}/tables/{unit}")
async def table(bid: BidDep, svc: Svc, *, no: int, unit: str) -> TableView:
    """The whole table a row of the document is in, joined over page breaks: the document's own cells."""
    return table_view(units_of(svc, find(bid, no)), unit)


# --- an Overview row's pictures and tables ----------------------------------------------


def _pictures_of(cites: Sequence[Rec]) -> list[Rec]:
    out: dict[tuple[int, str], Rec] = {}
    for c in cites:
        pid = picture_of(text(c, "id"))
        if pid:
            out.setdefault((number(c, "doc_no"), pid), {"kind": "picture", "doc_no": number(c, "doc_no"), "picture": pid,
                                                        "page_label": text(c, "page_label")})
    return list(out.values())


def _tables_of(cites: Sequence[Rec], units: Callable[[int], Sequence[Unit]]) -> list[Rec]:
    """The tables two or more of the cited rows are in, by their first row."""
    cited: dict[tuple[int, str], set[str]] = {}
    for c in cites:
        uid, no = text(c, "id"), number(c, "doc_no")
        if kind_of_id(uid) != "table_row":
            continue
        try:
            first = table_around(units(no), uid)[0].id
        except NotFound:
            continue
        cited.setdefault((no, first), set()).add(uid)
    return [{"kind": "table", "doc_no": no, "row": first, "rows_cited": len(ids)}
            for (no, first), ids in cited.items() if len(ids) >= 2]


def row_exhibits(facts: Sequence[Rec], units: Callable[[int], Sequence[Unit]]) -> list[Rec]:
    """The pictures an Overview row's facts were read from, then the tables two or more of their rows are in."""
    cites = [c for f in facts for c in recs(f, "citations")]
    return [*_pictures_of(cites), *_tables_of(cites, units)]


def units_by_no(svc: Services, bid: Bid) -> Callable[[int], Sequence[Unit]]:
    """The units of each document by its number, read once per request; none for a document that is gone or unread."""
    seen: dict[int, Sequence[Unit]] = {}

    def get(no: int) -> Sequence[Unit]:
        if no not in seen:
            try:
                seen[no] = units_of(svc, bid.document(no))
            except (KeyError, NotFound):
                seen[no] = []
        return seen[no]
    return get
