"""The documents of a bid: upload, change, remove, the lines of a call, and the speakers the model suggests."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request

from .. import playbooks
from ..bid import intake, upload
from ..bid.manifest import Bid, BidDocument
from ..domain.records import Rec
from ..ledger import BadRequest, NotFound
from ..read import check_upload
from .deps import BidDep, Svc
from .views import document_view
from .wire import DocPatch, DocumentView, LinesView, LineView, Ok

router = APIRouter()
MAX_UPLOAD = 100 * 1024 * 1024
UPLOAD_TYPES = (".pdf", ".docx", ".json", ".txt", ".md", ".csv", ".xlsx")
TOO_LARGE = "the file is larger than 100 MB"


async def read_body(request: Request) -> bytes:
    """The raw request body, refused with 413 as soon as it passes MAX_UPLOAD bytes."""
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > MAX_UPLOAD:
        raise HTTPException(413, TOO_LARGE)
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > MAX_UPLOAD:
            raise HTTPException(413, TOO_LARGE)
    return bytes(data)


def find(bid: Bid, no: int) -> BidDocument:
    try:
        return bid.document(no)
    except KeyError as e:
        raise NotFound(str(e.args[0]) if e.args else "no such document") from e


@router.post("/api/bids/{bid}/documents")
async def upload_document(bid: BidDep, request: Request, svc: Svc, *, name: str = "") -> DocumentView:
    """The raw file is the body; its type is read from `name`."""
    file_name = Path(name.replace("\\", "/")).name.strip()
    if Path(file_name).suffix.lower() not in UPLOAD_TYPES:
        raise BadRequest("this file type is not supported")
    data = await read_body(request)
    check_upload(file_name, data)
    return document_view(await upload.add_file(bid, data, file_name, small=svc.models.small()))


@router.patch("/api/bids/{bid}/documents/{no}")
async def patch_document(bid: BidDep, no: int, body: DocPatch, *, svc: Svc) -> DocumentView:
    fields: Rec = body.model_dump(exclude_unset=True)
    for key in ("doc_id", "playbook", "confirmed", "speakers", "speakers_confirmed"):
        if key in fields and fields[key] is None:
            raise BadRequest(f"{key} must not be null")
    before = find(bid, no).playbook
    doc = intake.update_document(bid, no, **fields)
    if doc.playbook != before and (not doc.voices or doc.speakers_model is None):  # became a call
        if await upload.suggest(bid, no, svc.models.small()):
            doc = bid.document(no)
    return document_view(doc)


@router.delete("/api/bids/{bid}/documents/{no}")
async def delete_document(bid: BidDep, no: int) -> Ok:
    find(bid, no)
    intake.remove_document(bid, no)
    return Ok()


@router.get("/api/bids/{bid}/documents/{no}/lines")
async def document_lines(bid: BidDep, no: int, limit: Annotated[int, Query(ge=1, le=5000)] = 400) -> LinesView:
    """The lines of a call in order, each with who speaks it ("" for a line no one speaks)."""
    find(bid, no)
    rows, total = await upload.lines(bid, no, limit)
    return LinesView(lines=[LineView.model_validate(r) for r in rows], total=total)


@router.post("/api/bids/{bid}/documents/{no}/speakers/suggest")
async def suggest_speakers(bid: BidDep, no: int, svc: Svc) -> DocumentView:
    client = svc.models.small()
    if client is None:
        raise BadRequest("OPENAI_API_KEY is not set")
    d = find(bid, no)
    if not playbooks.load(d.playbook).spoken:
        raise BadRequest("only a call transcript has speakers")
    if d.speakers_confirmed or d.result:
        raise BadRequest("the speakers of this document are confirmed")
    if not await upload.suggest(bid, no, client):
        raise BadRequest("the model gave no answer; try again")
    return document_view(bid.document(no))
