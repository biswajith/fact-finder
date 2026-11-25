"""The page image of a document of the bid, with the cited words highlighted."""

from __future__ import annotations

import asyncio
import json
import re

from fastapi import APIRouter
from fastapi.responses import Response

from ..domain.records import number, recs, text
from ..domain.units import BBox
from ..ledger import NotFound
from .deps import BidDep, LedgerDep, Svc
from .documents import find
from .views import bid_pdf

router = APIRouter()
PAGE_FILE = re.compile(r"^([0-9]+)\.png$")


def _box(raw: object) -> BBox | None:
    if isinstance(raw, list) and len(raw) == 4 and all(isinstance(v, (int, float)) for v in raw):
        return (float(raw[0]), float(raw[1]), float(raw[2]), float(raw[3]))
    return None


@router.get("/api/bids/{bid}/documents/{no}/pages/{page_file}")
async def page_image(bid: BidDep, ledger: LedgerDep, svc: Svc, *, no: int, page_file: str, fact_id: str | None = None) -> Response:
    """PNG of the page (`3.png`). With `fact_id`, the words that fact cites on this page are highlighted."""
    match = PAGE_FILE.match(page_file)
    if match is None:
        raise NotFound("no such page")
    page, doc = int(match.group(1)), find(bid, no)
    pdf = bid_pdf(bid, doc)
    if pdf is None:
        raise NotFound("this document has no page images")
    boxes: list[BBox | None] = []
    if fact_id:
        fact = ledger.state().get(fact_id)
        if fact is None:
            raise NotFound(f"no fact {fact_id}")
        boxes = [_box(c.get("bbox")) for c in recs(fact, "citations") if number(c, "page") == page and text(c, "doc_id") == doc.doc_id]
    key = (str(pdf), pdf.stat().st_mtime_ns, page, json.dumps(boxes))
    png = svc.pages.get(key)
    if png is None:
        try:
            png = await asyncio.to_thread(svc.renderer.render, pdf, page, boxes)
        except (IndexError, ValueError) as e:
            raise NotFound(f"no page {page}") from e
        svc.pages.put(key, png)
    return Response(png, media_type="image/png")
