"""The FastAPI app: JSON routes under /api, the chat stream, and the built frontend at /.

Routes follow WEB_UI_SPEC.md section 6. The server only reads a bid's files; every
change goes through `ledger.Ledger`. Needs the `web` extra (fastapi, uvicorn).
"""

from __future__ import annotations

import asyncio
import json
import re
from collections import Counter, OrderedDict
from pathlib import Path
from typing import AsyncIterator

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response, StreamingResponse
from pydantic import BaseModel, ConfigDict

from .. import playbooks
from ..bid import intake
from ..bid import process as BP
from ..bid.jobs import JobFailed, Jobs, Outcome
from ..bid.manifest import Bid, BidDocument, create_bid, list_bids, valid_date
from ..bid.order import issue_order
from ..extract import VERSION as EXTRACT_VERSION
from ..extract import classify
from ..ledger import Checker, Ledger, LedgerError, NotFound
from ..ledger.errors import BadRequest
from ..read import plain_text, read_bytes, tag
from ..store import Layout, ResultKey, ResultStore, version_of
from ..settings import Settings
from . import has_api_key, model_name
from . import runs as R
from ..chat import Agent, ChatStore, Planning, check_fact, chat
from ..chat.judge import planning_from
from ..llm import ChatClient, CompletionClient, OpenAIChat
from .runs import render_page
from .space import Space
from ..summaries import SECTIONS, SummaryService

STATIC = Path(__file__).parent / "static"
BUILD_COMMAND = "npm --prefix web install && npm --prefix web run build"
PAGE_CACHE = 32
MAX_PDF = 100 * 1024 * 1024
VOTES = (1, 3, 5)
BID_ID = re.compile(r"^[a-z0-9][a-z0-9._-]{0,80}$")
UPLOAD_TYPES = (".pdf", ".docx", ".json", ".txt", ".md", ".csv", ".xlsx")
AUDIENCES = ("", "internal", "external")
MAX_TIMELINE = 12  # facts one timeline block may show


class FactIn(BaseModel):
    category: str
    text: str
    flags: list[str] | None = None
    note: str | None = None
    citation_ids: list[str] | None = None


class FactPatch(BaseModel):
    text: str | None = None
    category: str | None = None
    flags: list[str] | None = None
    note: str | None = None
    reason: str | None = None


class Reason(BaseModel):
    reason: str | None = None


class ResolveIn(BaseModel):
    option: int | None = None
    text: str | None = None


class GenerateIn(BaseModel):
    sections: list[str] | None = None


class ChatIn(BaseModel):
    message: str


def bid_of(run: str) -> str:
    """The bid ID of run `_bids/<bid>`; anything else is a 404 (every run is a bid)."""
    prefix = "_bids/"
    if not run.startswith(prefix) or not BID_ID.match(run[len(prefix):]):
        raise NotFound("no such run")
    return run[len(prefix):]


class BidIn(BaseModel):
    name: str = ""
    deal_id: str = ""
    customer: str = ""
    due: str | None = None


class BidPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = None
    customer: str | None = None
    due: str | None = None
    team: list[dict] | None = None
    precedence: list[str] | None = None


class DocPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    doc_id: str | None = None
    playbook: str | None = None
    issue_number: int | str | None = None
    issue_date: str | None = None
    previous: str | None = None
    confirmed: bool | None = None
    speakers: list[dict] | None = None
    speakers_confirmed: bool | None = None


class BidPlanIn(BaseModel):
    votes: int | None = None


class BidProcessIn(BaseModel):
    confirm: bool = False
    votes: int | None = None
    model: str | None = None


class RelationIn(BaseModel):
    reason: str | None = None


def _csv(value: str | None) -> list[str]:
    return [v.strip() for v in (value or "").split(",") if v.strip()]


def _view(view: str) -> str:
    if view not in R.VIEWS:
        raise BadRequest(f"view must be one of: {', '.join(R.VIEWS)}")
    return view


def _ints(value: str, what: str) -> list[int]:
    try:
        return [int(v) for v in _csv(value)]
    except ValueError:
        raise BadRequest(f"{what} must be whole numbers separated by commas") from None


def fact_filters(q: str = "", categories: str = "", statuses: str = "", flags: str = "",
                 page_from: int | None = None, page_to: int | None = None, view: str = "All",
                 split_only: bool = False, edited: bool = False, include_deleted: bool = False,
                 docs: str = "", levels: str = "") -> dict:
    """The query parameters shared by /facts/list and /facts.csv. `docs` (document numbers) and
    `levels` only mean something in a bid."""
    pages = (page_from or 1, page_to or 10**9) if page_from or page_to else None
    return {"q": q, "categories": _csv(categories), "statuses": _csv(statuses), "flags": _csv(flags),
            "pages": pages, "view": _view(view), "split_only": split_only, "edited": edited,
            "include_deleted": include_deleted, "docs": _ints(docs, "docs"), "levels": _ints(levels, "levels")}


def with_computed(f: dict) -> dict:
    return {**f, "post_award": R.is_post_award(f), "affects_bid": R.affects_bid(f), "split": R.is_split(f)}


def filtered(ws: Space, p: dict, with_categories: bool = True) -> list[dict]:
    """Effective facts through every filter in `p` (the category filter only when asked), in document order."""
    state = ws.state()
    base = state.facts if p["include_deleted"] else state.visible()
    rows = R.filter_facts(base, p["categories"] if with_categories else None, p["statuses"], p["flags"],
                          p["q"], p["pages"], p["view"], p["split_only"])
    if p["edited"]:
        rows = [f for f in rows if f["edited"] or f["origin"] != "extracted"]
    if p["docs"]:
        rows = [f for f in rows if f.get("doc_no") in p["docs"]]
    if p["levels"]:
        rows = [f for f in rows if f.get("level") in p["levels"]]
    return R.document_order(rows)


async def read_body(request: Request) -> bytes:
    """The raw request body, refused with 413 as soon as it passes MAX_PDF bytes."""
    limit = MAX_PDF
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > limit:
        raise HTTPException(413, "the file is larger than 100 MB")
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > limit:
            raise HTTPException(413, "the file is larger than 100 MB")
    return bytes(data)


def check_pdf(data: bytes) -> int:
    """The page count of `data`; a 400 unless it is a readable PDF."""
    if not data.startswith(b"%PDF"):
        raise BadRequest("the file is not a PDF")
    import pymupdf

    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
        try:
            return doc.page_count
        finally:
            doc.close()
    except Exception as e:
        raise BadRequest("the file is not a readable PDF") from e


def check_upload(name: str, data: bytes) -> None:
    """A 400 unless `data` can be read as the kind of file its name says."""
    unreadable = BadRequest("the file could not be read")
    ext = Path(name.replace("\\", "/")).suffix.lower()
    if ext == ".pdf":
        check_pdf(data)
    elif ext == ".xlsx":
        import io

        try:
            from openpyxl import load_workbook

            load_workbook(io.BytesIO(data), read_only=True).close()
        except Exception as e:
            raise unreadable from e
    elif ext == ".docx":
        import io

        try:
            from docx import Document

            Document(io.BytesIO(data))
        except Exception as e:
            raise unreadable from e
    else:
        try:
            if not data.decode("utf-8-sig").strip():
                raise unreadable
        except UnicodeDecodeError as e:
            raise unreadable from e


def sse(event: dict) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


def create_app(runs_folder: str | Path, chat_model: ChatClient | None = None,
               summary_model: CompletionClient | None = None,
               chat_planning: Planning | None = None, checker: Checker | None = None,
               classifier=None, bid_client=None, speaker_model=None) -> FastAPI:
    """Build the app. Models are injected by tests; otherwise the OpenAI-backed ones are created
    on first use, and a missing OPENAI_API_KEY shows up as a chat error or a section error.
    `chat_planning` sets how each chat message is planned; with the real chat model and none
    given, it comes from FACT_EXTRACTOR_CHAT_PLAN_APPROVAL. An injected chat model gets none unless passed.
    `classifier` (an LLMClient) answers CLASSIFY at upload to a bid; `bid_client` (an LLMClient) reads a bid's
    documents when it is processed; `speaker_model` (an LLMClient) places a call's speakers on a side, and
    falls back to the client of CLASSIFY. Without them the OpenAI client is used, and only when a key is set."""
    root = Path(runs_folder)
    layout = Layout(root)
    app = FastAPI(title="fact-extractor web", docs_url=None, redoc_url=None)
    app.state.summaries = summaries = SummaryService(summary_model)
    app.state.chat_model = chat_model or OpenAIChat()
    app.state.chat_planning = chat_planning if chat_planning is not None or chat_model is not None else planning_from(Settings.load())
    # Added facts are checked against existing ones (ledger.consistency); like planning, only with the real chat model
    # unless a checker is passed, so tests never call the API by accident.
    app.state.checker = checker if checker is not None or chat_model is not None else Checker()
    spaces: dict[Path, Space] = {}
    pages: OrderedDict[tuple, bytes] = OrderedDict()
    jobs = Jobs()

    def get_bid(bid_id: str) -> Bid:
        """The bid, or a 404. The ID is checked before it is used to make a path."""
        if not BID_ID.match(bid_id or ""):
            raise NotFound("no such bid")
        bid = Bid(layout, bid_id)
        if not bid.exists():
            raise NotFound("no such bid")
        return bid

    def ws_for(run: str) -> Space:
        bid = get_bid(bid_of(run))
        if not bid.paths.facts.is_file():
            raise NotFound("no such run")
        return spaces.setdefault(bid.folder.resolve(), Space(bid))

    @app.exception_handler(LedgerError)
    async def _workspace_error(_: Request, e: LedgerError) -> JSONResponse:
        return JSONResponse({"detail": str(e)}, status_code=e.status)

    @app.exception_handler(RequestValidationError)
    async def _invalid(_: Request, e: RequestValidationError) -> JSONResponse:
        first = e.errors()[0] if e.errors() else {}
        where = ".".join(str(p) for p in first.get("loc", ())[1:])
        return JSONResponse({"detail": f"invalid request: {where} {first.get('msg', '')}".strip()}, status_code=400)

    def changed(ws: Space) -> None:
        summaries.notify_change(ws.ledger)

    def forget(bid: Bid) -> None:
        """Drop the cached space of the bid, so the next read loads the facts as they are now."""
        spaces.pop(bid.folder.resolve(), None)

    def entry(d: BidDocument) -> dict:
        """A document of the manifest with what is still missing before it may be read."""
        return {**d.to_json(), "run": d.result, "missing": intake.ready(d)}

    def bid_view(bid: Bid) -> dict:
        m = bid.manifest()
        pbs = [{"name": pb.name, "description": pb.description, "role": pb.role, "spoken": pb.spoken,
                "level": pb.level, "visibility": pb.visibility, "calls": list(pb.calls), "votes": pb.votes}
               for pb in playbooks.all()]
        head = {k: v for k, v in m.to_json().items() if k != "documents"}
        team = [{"name": t.get("name", ""), "role": t.get("role", "")} for t in m.team]
        return {**head, "team": team, "documents": [entry(d) for d in m.documents],
                "order": [d.doc_id for d in issue_order(m)], "playbooks": pbs,
                "run": f"_bids/{bid.bid_id}" if bid.paths.facts.is_file() else ""}

    def bid_pdf(bid: Bid, d: BidDocument) -> Path | None:
        """The uploaded PDF of a document of the bid; None when it is another kind of file."""
        path = bid.paths.file(d.file)
        return path if d.file.lower().endswith(".pdf") and path.is_file() else None

    def bid_documents(ws: Space) -> list[dict]:
        out = []
        for d in issue_order(ws.bid.manifest()):
            if not d.result:
                continue
            pb = playbooks.load(d.playbook)
            out.append({"no": d.no, "doc_id": d.doc_id, "file_name": d.file_name, "playbook": d.playbook,
                        "level": pb.level, "visibility": pb.visibility, "issue_date": d.issue_date,
                        "issue_number": d.issue_number, "has_pdf": bid_pdf(ws.bid, d) is not None})
        return out

    # --- runs ---
    @app.get("/api/status")
    async def status() -> dict:
        return {"model": model_name(), "has_key": has_api_key(), "runs_folder": str(root)}

    @app.get("/api/runs")
    async def runs() -> list[dict]:
        out = []
        for b in list_bids(layout):
            if not b["run"]:
                continue
            bid = Bid(layout, b["bid_id"])
            m = bid.manifest()
            out.append({"run": b["run"], "doc_id": b["bid_id"], "run_id": "bid", "facts": b["facts"], "modified": b["modified"],
                        "has_pdf": any(bid_pdf(bid, d) is not None for d in m.documents),
                        "corrections": Space(bid).ledger.live_count(), "kind": "bid", "name": b["name"] or b["bid_id"],
                        "documents": b["documents"]})
        return out

    # --- facts ---
    @app.get("/api/facts")
    async def facts(run: str, include_deleted: int = 0) -> dict:
        ws = ws_for(run)
        r, state = ws.run(), ws.state()
        out = {"doc_id": r.doc_id, "run_id": r.run_id, "pages": r.pages,
               "facts": [with_computed(f) for f in (state.facts if include_deleted else state.visible())]}
        out["documents"] = bid_documents(ws)
        return out

    @app.get("/api/facts/list")
    async def facts_list(run: str, p: dict = Depends(fact_filters)) -> dict:
        ws = ws_for(run)
        rows = filtered(ws, p)
        others = filtered(ws, p, with_categories=False)
        by_category = Counter(f["category"] for f in others)
        return {"total": len(rows), "by_category": dict(by_category),
                "items": [{"kind": it.kind, "fact_ids": [f["fact_id"] for f in it.facts]} for it in R.items(rows)]}

    @app.get("/api/facts.csv")
    async def facts_csv(run: str, audience: str = "", p: dict = Depends(fact_filters)) -> Response:
        if audience not in AUDIENCES:
            raise BadRequest(f"audience must be one of: {', '.join(a for a in AUDIENCES if a)}")
        ws = ws_for(run)
        r = ws.run()
        name = R.csv_name(r.doc_id, r.run_id)
        rows = filtered(ws, p)
        if audience == "external":
            rows, name = R.external_view(rows), name.replace("_facts.csv", "_facts_external.csv")
        return Response(R.to_csv(rows, bid=True), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})

    @app.get("/api/overview")
    async def overview(run: str, view: str = "All") -> dict:
        ws = ws_for(run)
        _view(view)
        everything = ws.state().visible()
        facts = [f for f in everything if R.in_view(f, view)]
        return {
            "overview": R.overview(facts),
            "counts": {
                "needs_review": sum(f["status"] == "needs_review" for f in facts),
                "conflicts": sum(f["status"] == "conflict" for f in facts),
                "risk": sum("risk" in f["flags"] for f in facts),
                "mandatory": sum("mandatory" in f["flags"] for f in facts),
                "unclear": sum("unclear" in f["flags"] for f in facts),
            },
            "by_category": dict(Counter(f["category"] for f in facts)),
            "has_post_award": any(R.is_post_award(f) for f in everything),
            "views": list(R.VIEWS),
        }

    @app.get("/api/timeline")
    async def timeline(run: str, fact_ids: str = "") -> dict:
        ids = list(dict.fromkeys(i.strip() for i in fact_ids.split(",") if i.strip()))
        if not ids or len(ids) > MAX_TIMELINE:
            raise BadRequest(f"fact_ids must name 1 to {MAX_TIMELINE} facts")
        state = ws_for(run).state()
        found = [f for f in (state.get(i) for i in ids) if f is not None and not f["deleted"]]
        return {"rows": R.timeline(found)}

    @app.get("/api/report")
    async def report(run: str) -> JSONResponse:
        rep = ws_for(run).run().report
        if rep is None:
            raise NotFound("this run has no report")
        return JSONResponse(rep)

    @app.post("/api/facts")
    async def add_fact(run: str, body: FactIn) -> dict:
        ws = ws_for(run)
        f = ws.ledger.add(body.model_dump(exclude_none=True), source="ui")
        check = await check_fact(ws.ledger, app.state.checker, f, source="ui")
        changed(ws)
        return {**f, **({"check": check} if check else {})}

    @app.patch("/api/facts/{fact_id}")
    async def patch_fact(fact_id: str, run: str, body: FactPatch) -> dict:
        ws = ws_for(run)
        fields = body.model_dump(exclude_unset=True)
        reason = fields.pop("reason", None) or ""
        f = ws.ledger.edit_fact(fact_id, fields, reason, source="ui")
        check = await check_fact(ws.ledger, app.state.checker, f, source="ui", kind="edited") if "text" in fields else {}
        changed(ws)
        return {**f, **({"check": check} if check else {})}

    @app.delete("/api/facts/{fact_id}")
    async def delete_fact(fact_id: str, run: str, body: Reason | None = None) -> dict:
        ws = ws_for(run)
        ws.ledger.delete(fact_id, (body.reason if body else None) or "", source="ui")
        changed(ws)
        return {"ok": True}

    @app.post("/api/facts/{fact_id}/restore")
    async def restore_fact(fact_id: str, run: str) -> dict:
        ws = ws_for(run)
        f = ws.ledger.restore(fact_id, source="ui")
        changed(ws)
        return f

    # --- corrections and conflicts ---
    @app.get("/api/corrections")
    async def corrections(run: str) -> list[dict]:
        return ws_for(run).ledger.corrections()

    @app.post("/api/corrections/{entry_id}/undo")
    async def undo(entry_id: str, run: str) -> dict:
        ws = ws_for(run)
        ws.ledger.undo(entry_id, source="ui")
        changed(ws)
        return {"ok": True}

    @app.get("/api/conflicts")
    async def conflicts(run: str) -> list[dict]:
        return ws_for(run).state().conflicts

    @app.post("/api/conflicts/{conflict_id}/resolve")
    async def resolve(conflict_id: str, run: str, body: ResolveIn) -> dict:
        ws = ws_for(run)
        c = ws.ledger.resolve(conflict_id, body.option, body.text, source="ui")
        changed(ws)
        return c

    @app.post("/api/conflicts/{conflict_id}/reopen")
    async def reopen(conflict_id: str, run: str) -> dict:
        ws = ws_for(run)
        c = ws.ledger.reopen(conflict_id, source="ui")
        changed(ws)
        return c

    # --- summaries ---
    @app.get("/api/summaries")
    async def get_summaries(run: str) -> dict:
        return summaries.view(ws_for(run).ledger)

    @app.post("/api/summaries/generate")
    async def generate(run: str, body: GenerateIn | None = None) -> dict:
        ws = ws_for(run)
        keys = body.sections if body else None
        known = [s.key for s in SECTIONS]
        bad = [k for k in keys or [] if k not in known]
        if bad:
            raise HTTPException(400, f"unknown section {bad[0]}; sections: {', '.join(known)}")
        summaries.generate(ws.ledger, keys or None)
        return {"sections": summaries.sections(ws.ledger), "updating": True}

    # --- page image ---
    @app.get("/api/page")
    async def page(run: str, page: int, fact_id: str | None = None, doc: str | None = None) -> Response:
        ws = ws_for(run)
        f = None
        if fact_id:
            f = ws.state().get(fact_id)
            if f is None:
                raise NotFound(f"no fact {fact_id}")
        bid = ws.bid
        docs = issue_order(bid.manifest())
        if doc:
            found = next((d for d in docs if d.doc_id == doc), None)
            if found is None:
                raise NotFound(f"no document {doc}")
        elif f is not None:
            cited = next((c["doc_id"] for c in f["citations"] if c["page"] == page and c["doc_id"]), "")
            found = next((d for d in docs if d.doc_id == cited), None)
            if found is None:
                raise NotFound("this fact cites no document on that page")
        else:
            found = next((d for d in docs if bid_pdf(bid, d)), None)
            if found is None:
                raise NotFound("this document has no page images")
        pdf = bid_pdf(bid, found)
        if pdf is None:
            raise NotFound("this document has no page images")
        doc_id = found.doc_id
        boxes: list = []
        if f is not None:
            boxes = [c["bbox"] for c in f["citations"] if c["page"] == page and c["bbox"] and (not doc_id or c["doc_id"] == doc_id)]
        key = (str(pdf), pdf.stat().st_mtime_ns, doc_id, page, json.dumps(boxes))
        png = pages.get(key)
        if png is None:
            try:
                png = await asyncio.to_thread(render_page, pdf, page, boxes)
            except (IndexError, ValueError) as e:
                raise NotFound(f"no page {page}") from e
            pages[key] = png
            while len(pages) > PAGE_CACHE:
                pages.popitem(last=False)
        else:
            pages.move_to_end(key)
        return Response(png, media_type="image/png")


    # --- bids: many documents, one fact list ---
    def check_due(value: str | None) -> str | None:
        """The due date as YYYY-MM-DD, or None for none; a 400 for anything else."""
        if value in (None, ""):
            return None
        if not valid_date(value):
            raise BadRequest("the due date must be YYYY-MM-DD")
        return value

    @app.get("/api/bids")
    async def list_bids_route() -> list[dict]:
        return list_bids(layout)

    @app.post("/api/bids")
    async def create_bid_route(body: BidIn) -> dict:
        if not body.name.strip():
            raise BadRequest("name is missing")
        due = check_due(body.due)
        return bid_view(create_bid(layout, body.name, body.deal_id.strip(), customer=body.customer, due=due))

    @app.get("/api/bids/{bid_id}")
    async def get_bid_route(bid_id: str) -> dict:
        return bid_view(get_bid(bid_id))

    def clean_team(raw: list[dict]) -> list[dict]:
        team, seen = [], set()
        for t in raw or []:
            name = t.get("name") if isinstance(t, dict) else None
            if not isinstance(name, str):
                raise BadRequest("every team member needs a name")
            role = t.get("role", "")
            role = "" if role is None else role
            if not isinstance(role, str):
                raise BadRequest("a team member's role must be text")
            if name.strip() and name.strip().casefold() not in seen:
                seen.add(name.strip().casefold())
                team.append({"name": name.strip(), "role": role.strip()})
        return team

    @app.patch("/api/bids/{bid_id}")
    async def patch_bid(bid_id: str, body: BidPatch) -> dict:
        bid = get_bid(bid_id)
        fields = body.model_dump(exclude_unset=True)
        if "name" in fields and not (fields["name"] or "").strip():
            raise BadRequest("name must not be empty")
        if "customer" in fields and not isinstance(fields["customer"], str):
            raise BadRequest("customer must be text")
        due = check_due(fields["due"]) if "due" in fields else None
        team = clean_team(fields["team"]) if "team" in fields else None
        rebuild = False
        with bid.lock:
            m = bid.manifest()
            if "precedence" in fields:
                order = fields["precedence"] or None
                known = {d.doc_id for d in m.documents}
                if order is not None and (len(set(order)) != len(order) or not set(order) <= known):
                    raise BadRequest("precedence must list each document of the bid once, by its ID")
                rebuild = order != m.precedence
                m.precedence = order
            if "name" in fields:
                m.name = fields["name"].strip()
            if "customer" in fields:
                m.customer = (fields["customer"] or "").strip()
            if "due" in fields:
                m.due = due
            if team is not None:
                m.team = team
            bid.save(m)
            if team is not None:
                for d in m.documents:
                    if d.playbook in playbooks.names() and not d.speakers_confirmed and not d.result:
                        intake.refresh_speakers(bid, d.no)
        if rebuild and bid.paths.facts.is_file():
            await asyncio.to_thread(BP.build, bid)
            forget(bid)
        return bid_view(bid)

    @app.post("/api/bids/{bid_id}/documents")
    async def upload_document(bid_id: str, request: Request, name: str = "") -> dict:
        bid = get_bid(bid_id)
        file_name = Path(name.replace("\\", "/")).name.strip()
        if Path(file_name).suffix.lower() not in UPLOAD_TYPES:
            raise BadRequest("this file type is not supported")
        data = await read_body(request)
        check_upload(file_name, data)
        try:
            doc = await asyncio.to_thread(intake.add_document, bid, data, file_name)
        except ValueError as e:
            raise BadRequest(str(e)) from e
        client = small_client(classifier)
        if client is not None:  # one small call; any failure leaves the rules' proposal
            try:
                words = await asyncio.to_thread(plain_text, data, file_name, words=classify.FIRST_WORDS, pages=5)
                got = await classify.by_model(file_name, words, client, rules=doc.proposed) if words.strip() else None
                if got is not None:
                    doc = await asyncio.to_thread(intake.set_proposal, bid, doc.no, got)
            except Exception:
                pass
        await suggest_speakers(bid, doc.no, small_client(speaker_model or classifier))
        return entry(bid.document(doc.no))

    def small_client(injected):
        """The client for a small call: the injected one, else the OpenAI client when a key is set, else None."""
        if injected is not None or not has_api_key():
            return injected
        try:
            from ..llm import OpenAIClient

            return OpenAIClient()
        except Exception:
            return None

    async def suggest_speakers(bid: Bid, no: int, client) -> bool:
        """For an unconfirmed call: ask the model who speaks each line, when that is not known yet, then
        who is on which side. Any failure leaves what was there."""
        d = bid.document(no)
        if client is None or d.speakers_confirmed or d.result or not playbooks.load(d.playbook).spoken:
            return False
        try:
            if not d.voices and await BP.read_voices(bid, no, client) is None:
                return False
            return await BP.suggest_speakers(bid, no, client) is not None
        except Exception:
            return False

    @app.post("/api/bids/{bid_id}/documents/{no}/speakers/suggest")
    async def suggest_route(bid_id: str, no: int) -> dict:
        bid = get_bid(bid_id)
        client = small_client(speaker_model or classifier)
        if client is None:
            raise BadRequest("OPENAI_API_KEY is not set")
        d = one_document(bid.document, no)
        if not playbooks.load(d.playbook).spoken:
            raise BadRequest("only a call transcript has speakers")
        if d.speakers_confirmed or d.result:
            raise BadRequest("the speakers of this document are confirmed")
        if not await suggest_speakers(bid, no, client):
            raise BadRequest("the model gave no answer; try again")
        return entry(bid.document(no))

    @app.get("/api/bids/{bid_id}/documents/{no}/lines")
    async def document_lines(bid_id: str, no: int, limit: int = Query(400, ge=1, le=5000)) -> dict:
        """The lines of a call in order, each with who speaks it ("" for a line no one speaks)."""
        bid = get_bid(bid_id)
        d = one_document(bid.document, no)
        if not playbooks.load(d.playbook).spoken:
            raise BadRequest("only a call transcript has lines with speakers")
        tagged = tag(await asyncio.to_thread(read_bytes, bid.data(d), d.file_name, d.doc_id))
        voices = d.voices or {}
        units = list(tagged.anchors.values())
        return {"lines": [{"id": a.id, "text": a.text, "speaker": voices.get(a.id, "")} for a in units[:limit]],
                "total": len(units)}

    def one_document(fn, *args, **kw) -> BidDocument:
        try:
            return fn(*args, **kw)
        except KeyError as e:
            raise NotFound(str(e.args[0]) if e.args else "no such document") from e
        except ValueError as e:
            raise BadRequest(str(e)) from e

    @app.patch("/api/bids/{bid_id}/documents/{no}")
    async def patch_document(bid_id: str, no: int, body: DocPatch) -> dict:
        bid = get_bid(bid_id)
        fields = body.model_dump(exclude_unset=True)
        for key in ("doc_id", "playbook", "confirmed", "speakers", "speakers_confirmed"):
            if key in fields and fields[key] is None:
                raise BadRequest(f"{key} must not be null")
        before = one_document(bid.document, no).playbook
        doc = one_document(intake.update_document, bid, no, **fields)
        if doc.playbook != before and (not doc.voices or doc.speakers_model is None):  # became a call
            if await suggest_speakers(bid, no, small_client(speaker_model or classifier)):
                doc = bid.document(no)
        return entry(doc)

    @app.delete("/api/bids/{bid_id}/documents/{no}")
    async def delete_document(bid_id: str, no: int) -> dict:
        bid = get_bid(bid_id)
        one_document(lambda: intake.remove_document(bid, no))
        return {"ok": True}

    def plan_bid(bid: Bid, votes: int | None) -> dict:
        m = bid.manifest()
        store = ResultStore(layout)
        planned, skipped = [], []
        for d in issue_order(m):
            if d.result:
                continue
            if not d.confirmed:
                skipped.append({"no": d.no, "doc_id": d.doc_id, "why": "type not confirmed"})
                continue
            pb = playbooks.load(d.playbook)
            row = {"no": d.no, "doc_id": d.doc_id, "file_name": d.file_name, "playbook": d.playbook,
                   "missing": intake.ready(d), "units": 0, "calls": [], "total_calls": 0, "stored": None, "error": ""}
            try:
                tagged = tag(read_bytes(bid.data(d), d.file_name, d.doc_id))
                rows = R.plan_rows(tagged, votes, pb)
                row.update(units=len(tagged.anchors), calls=rows, total_calls=sum(r["times"] for r in rows))
                found = store.find(ResultKey(d.doc_id, d.sha256, version_of(EXTRACT_VERSION, pb.key)))
                if found is not None:
                    meta = store.meta(found)
                    row["stored"] = {"run": found.result_id, "facts": meta.get("facts"), "created": found.created}
            except Exception as e:
                row["error"] = f"could not read this document: {e}"
            planned.append(row)
        return {"documents": planned, "skipped": skipped, "relate_again": BP.needs_relate(bid, m),
                "total_calls": sum(r["total_calls"] for r in planned)}

    def check_votes(votes: int | None) -> None:
        if votes is not None and votes not in VOTES:
            raise BadRequest(f"votes must be one of {', '.join(map(str, VOTES))}")

    @app.post("/api/bids/{bid_id}/plan")
    async def plan_route(bid_id: str, body: BidPlanIn | None = None) -> dict:
        bid = get_bid(bid_id)
        votes = body.votes if body else None
        check_votes(votes)
        return await asyncio.to_thread(plan_bid, bid, votes)

    def bid_work(bid: Bid, votes: int | None, model: str | None):
        """The work of one job: read every ready document in issue order, run RELATE again where documents were added
        before others, then GROUP, the pair check and the fact list. One event loop for the whole job."""
        def work(say) -> Outcome:
            async def go() -> tuple[int, list[str]]:
                client = bid_client
                if client is None:
                    from ..llm import OpenAIClient

                    client = OpenAIClient(model or None)
                checking = app.state.checker
                ledger = Ledger(bid)
                # a model client is tied to the loop it first runs in, and this job's loop ends with the job
                writer = summaries if summary_model is not None else SummaryService(log=summaries.log)
                opts = BP.Options(votes=votes, on_step=say, after_build=lambda: writer.build_missing(ledger))
                reader = BP.Reader(bid, client, ResultStore(layout), opts=opts)
                return await reader.run(checking.decisions() if checking is not None else None)

            try:
                n, failed = asyncio.run(go())
                docs = [d for d in bid.manifest().documents if d.result]
                if not docs or not n:
                    raise JobFailed("no document was extracted" + (": " + "; ".join(failed) if failed else ""))
                return Outcome(f"{n} facts from {len(docs)} documents" + (f"; failed: {'; '.join(failed)}" if failed else ""),
                               f"_bids/{bid.bid_id}")
            finally:
                forget(bid)

        return work

    @app.post("/api/bids/{bid_id}/process")
    async def process_route(bid_id: str, body: BidProcessIn) -> dict:
        bid = get_bid(bid_id)
        if not body.confirm:
            raise BadRequest("confirm must be true: reading the documents calls the model and spends API tokens")
        if bid_client is None and not has_api_key():
            raise BadRequest("OPENAI_API_KEY is not set")
        check_votes(body.votes)
        m = bid.manifest()
        waiting = [d for d in m.documents if d.confirmed and not d.result]
        problems = [f"d{d.no}: {', '.join(intake.ready(d))}" for d in waiting if intake.ready(d)]
        if problems:
            raise BadRequest("these documents are not ready: " + "; ".join(problems))
        if not waiting and not any(d.result for d in m.documents):
            raise BadRequest("the bid has no confirmed document")
        return {"job_id": jobs.submit(bid.bid_id, bid_work(bid, body.votes, (body.model or "").strip() or None))}

    @app.get("/api/extract/{job_id}")
    async def extract_status(job_id: str) -> dict:
        job = jobs.get(job_id)
        if job is None:
            raise NotFound("no such extraction")
        return job.view()

    # --- relations and groups of a bid ---
    def touched(ws: Space, key: str, value: str) -> list[str]:
        """The IDs of the facts that now carry relation `value` (key "relation") or sit in group `value`."""
        if key == "relation":
            return [f["fact_id"] for f in ws.state().facts if any(r.get("id") == value for r in f.get("relations") or [])]
        return [f["fact_id"] for f in ws.state().facts if f.get("group_id") == value]

    def changed_facts(ws: Space, ids: list[str]) -> list[dict]:
        state = ws.state()
        return [with_computed(f) for f in (state.get(i) for i in ids) if f is not None]

    @app.post("/api/relations/{rid}/reject")
    async def reject_relation(rid: str, run: str, body: RelationIn | None = None) -> dict:
        ws = ws_for(run)
        ids = touched(ws, "relation", rid)
        await asyncio.to_thread(ws.ledger.reject_relation, rid, "ui", (body.reason if body else None) or "")
        changed(ws)
        ids = ids or touched(ws, "relation", rid)
        return {"ok": True, "relation_id": rid, "rejected": True, "facts": changed_facts(ws, ids)}

    @app.post("/api/groups/{gid}/ungroup")
    async def ungroup(gid: str, run: str, body: RelationIn | None = None) -> dict:
        ws = ws_for(run)
        ids = touched(ws, "group", gid)
        await asyncio.to_thread(ws.ledger.ungroup, gid, "ui", (body.reason if body else None) or "")
        changed(ws)
        ids = ids or touched(ws, "group", gid)
        return {"ok": True, "group_id": gid, "ungrouped": True, "facts": changed_facts(ws, ids)}

    # --- chat ---
    @app.get("/api/chat")
    async def get_chat(run: str) -> list[dict]:
        return ChatStore(ws_for(run).bid).messages()

    @app.get("/api/chat/sessions")
    async def chat_sessions(run: str) -> list[dict]:
        """Every chat session of the run, newest first, with its totals (chat/sessions.py)."""
        return ChatStore(ws_for(run).bid).sessions()

    @app.get("/api/chat/sessions/{session_id}")
    async def chat_session_events(run: str, session_id: str) -> dict:
        """One session's metadata and its full event log."""
        store = ChatStore(ws_for(run).bid)
        events = store.events(session_id)  # not found when there is no such session
        meta = next((s for s in store.sessions() if s["session_id"] == session_id), None)
        return {"session": meta, "events": events}

    @app.delete("/api/chat/sessions/{session_id}")
    async def delete_chat_session(run: str, session_id: str) -> dict:
        """Delete one session's log; deleting the current session also clears the chat."""
        return ChatStore(ws_for(run).bid).delete(session_id)

    @app.delete("/api/chat/sessions")
    async def delete_chat_sessions(run: str) -> dict:
        """Delete every session log of the run and clear the chat."""
        return ChatStore(ws_for(run).bid).delete_all()

    @app.delete("/api/chat")
    async def clear_chat(run: str) -> dict:
        ChatStore(ws_for(run).bid).clear()
        return {"ok": True}

    @app.post("/api/chat")
    async def post_chat(run: str, body: ChatIn) -> StreamingResponse:
        ws = ws_for(run)
        if not body.message.strip():
            raise HTTPException(400, "message must not be empty")

        async def events() -> AsyncIterator[str]:
            agent = Agent(ws.ledger, summaries, app.state.chat_model, app.state.chat_planning, app.state.checker)
            async for ev in chat(agent, body.message.strip()):
                yield sse(ev)

        return StreamingResponse(events(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    # --- frontend (registered last, so every API route wins) ---
    @app.get("/{path:path}", include_in_schema=False)
    async def frontend(path: str) -> Response:
        if path == "api" or path.startswith("api/"):
            raise HTTPException(404, "not found")
        index = STATIC / "index.html"
        if not index.is_file():
            return HTMLResponse(
                "<!doctype html><title>fact-extractor web</title><h1>The frontend is not built</h1>"
                f"<p>Run <code>{BUILD_COMMAND}</code> from the repository root, then reload.</p>"
                "<p>The API is running at <code>/api/status</code>.</p>", status_code=200)
        target = (STATIC / path).resolve()
        if path and target.is_file() and target.is_relative_to(STATIC.resolve()):
            # hashed bundles under assets/ never change; everything else (index.html) must revalidate
            cc = "public, max-age=31536000, immutable" if path.startswith("assets/") else "no-cache"
            return FileResponse(target, headers={"Cache-Control": cc})
        return FileResponse(index, headers={"Cache-Control": "no-cache"})

    return app


RUNS_ENV = "FACT_EXTRACTOR_RUNS"


def dev_app() -> FastAPI:
    """The app for `serve(reload=True)`: uvicorn imports it again in a new process after every code change,
    so the runs folder comes from the environment."""
    import os

    return create_app(os.environ.get(RUNS_ENV, "runs"))


def serve(runs_folder: str, port: int, reload: bool = False) -> None:
    """Serve the app. With `reload`, the server restarts whenever a Python file of the package changes
    (development only: a restart drops uploads waiting to be confirmed and stops a running extraction)."""
    import uvicorn

    print(f"fact-extractor web: http://127.0.0.1:{port}  (runs folder: {runs_folder})")
    if reload:
        import os

        os.environ[RUNS_ENV] = str(runs_folder)
        uvicorn.run("fact_extractor.web.server:dev_app", factory=True, host="127.0.0.1", port=port, log_level="warning",
                    reload=True, reload_dirs=[str(Path(__file__).resolve().parents[1])])
        return
    uvicorn.run(create_app(runs_folder), host="127.0.0.1", port=port, log_level="warning")
