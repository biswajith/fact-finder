"""The response outline of a bid: one stored outline as the chat's card shows it and as a Markdown download, and the bid's latest
outline in full, as the outline page draws it; and clearing every outline of the bid, so it is made again from nothing. Each is read with the open conflicts that hold an item of it as they are now (a
settled one is gone at once) and with its questions closed by an answer that changed nothing. No model is called."""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import Response

from ..domain.records import Rec, items, number, recs, sub, text
from ..ledger import BadRequest, Ledger, NotFound
from ..matrix import MatrixService
from ..outline import (OutlineError, answerable, answers_of, changed_since, conflict_links, conflict_section, planning_section, counts_of,
                       internal_fact_ids, latest_outline, open_questions, page_record, shown_instructions, shown_question)
from ..outline.building import STATE, finding_view
from ..outline.edit import STALE
from ..outline.fields import fields_of, owners_of, set_planning
from ..outline.stored import clear_outlines, closed_questions, replace_outline, stored_outline
from ..store.layout import BidPaths
from .deps import BidDep, LedgerDep, Svc
from .wire import OutlineOut, OutlinePageOut, OutlinePlanningIn

router = APIRouter()


def _links(ledger: Ledger, record: Rec) -> list[Rec]:
    """The open conflicts of the bid that hold an item of the outline, as they are now."""
    return conflict_links(record, ledger.state().conflicts, internal_fact_ids(ledger))


def _is_latest(paths: BidPaths, record: Rec) -> bool:
    latest = latest_outline(paths)
    return latest is not None and text(latest, "id") == text(record, "id")


def _outline_out(paths: BidPaths, found: Rec, ledger: Ledger) -> OutlineOut:
    """The stored outline as the chat's card shows it: the parts with their counts, the open questions, the answers (with those that
    closed a question with no change), the open conflicts that hold an item of it, the customer's instructions and its counts."""
    closed = closed_questions(paths, text(found, "id"))
    latest = _is_latest(paths, found)
    return OutlineOut.model_validate({
        "id": text(found, "id"), "about": text(found, "about"), "created": text(found, "created"), "latest": latest,
        "parts": [{"key": text(p, "key"), "title": text(p, "title"), "kind": text(p, "kind"), "proposed": p.get("proposed") is True,
                   "returned_as": [str(r) for r in items(p, "returned_as")], "items": len(items(p, "items")),
                   "mentioned": len(items(p, "also")), "criteria": len(items(p, "criteria")), **fields_of(p)}
                  for p in recs(found, "parts")],
        "questions": [shown_question(q) for q in open_questions(found, closed)],
        "answers": answers_of(found, closed),
        "answerable": latest and not answerable(found),
        "conflicts": [{"id": text(c, "conflict_id"), **{k: c[k] for k in ("title", "internal", "labels", "parts")}} for c in _links(ledger, found)],
        "instructions": shown_instructions(found),
        "counts": counts_of(found), "owners": owners_of(found),
        "changes": len(items(sub(found, "repair"), "changes")), "faults": len(items(found, "faults"))})


def _repair_view(found: Rec) -> Rec:
    """What the check of the draft found and did, from the stored record's `repair`, in words (part keys as titles): each finding with
    its state and what was done, the items moved and the parts before and after. Empty for an outline stored without it."""
    rep = sub(found, "repair")
    names = {text(p, "key"): text(p, "title") for p in recs(found, "parts")}
    for pair in [*items(rep, "before_titles"), *items(rep, "after_titles")]:
        if isinstance(pair, list) and len(pair) == 2 and isinstance(pair[0], str) and isinstance(pair[1], str):
            names.setdefault(pair[0], pair[1])
    changes = recs(rep, "changes")
    shown = [finding_view(f, changes, names) for f in recs(rep, "findings") if text(f, "state") in STATE]
    return {"findings": [{k: v[k] for k in ("id", "text", "state", "did", "parts")} for v in shown],
            "moved_items": number(rep, "moved_items"), "parts_before": number(rep, "parts_before"), "parts_after": number(rep, "parts_after")}


def _stored(paths: BidPaths, outline_id: str) -> Rec:
    found = stored_outline(paths, outline_id)
    if found is None:
        raise NotFound(f"no outline {outline_id}")
    return found


@router.get("/api/bids/{bid}/chat/outlines/{outline_id}")
async def outline(bid: BidDep, ledger: LedgerDep, *, outline_id: str) -> OutlineOut:
    """A response outline the chat built, as stored: what an `[[outline:ID]]` line of an answer shows."""
    return _outline_out(bid.paths, _stored(bid.paths, outline_id), ledger)


@router.get("/api/bids/{bid}/chat/outlines/{outline_id}/outline.md")
async def outline_file(bid: BidDep, ledger: LedgerDep, *, outline_id: str) -> Response:
    """The outline as a Markdown file to download, with the open conflicts that hold an item of it as they are now (one from a call
    or deal notes by its ID only)."""
    found = _stored(bid.paths, outline_id)
    return Response(text(found, "markdown") + planning_section(found) + conflict_section(_links(ledger, found)), media_type="text/markdown; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="outline.md"'})


def _page(bid: BidDep, ledger: Ledger, svc: Svc) -> OutlinePageOut:
    """The bid's latest outline in full, as the outline page draws it (404 when none has been made)."""
    found = latest_outline(bid.paths)
    if found is None:
        raise NotFound("no outline has been made for this bid")
    view = MatrixService(svc.holder.model).view(ledger)
    stale = changed_since(ledger, view, found)
    page = page_record(found, closed=closed_questions(bid.paths, text(found, "id")), links=_links(ledger, found))
    why = text(page, "editable") or (f"the bid changed since outline {text(found, 'id')} was made: make the outline again{STALE}" if stale else "")
    return OutlinePageOut.model_validate({**page, "stale": stale, "editable": why, "answerable": page["answerable"] is True and not stale,
                                       "repair": _repair_view(found)})


@router.get("/api/bids/{bid}/outline")
async def latest(bid: BidDep, ledger: LedgerDep, svc: Svc) -> OutlinePageOut:
    """The bid's latest outline in full, as the outline page draws it, with whether the bid changed since it was made (`stale`) and
    whether it can be changed in words (`editable`: empty, or why not) or answered. 404 when no outline has been made."""
    return _page(bid, ledger, svc)


@router.post("/api/bids/{bid}/outline/planning")
async def plan(bid: BidDep, ledger: LedgerDep, svc: Svc, *, body: OutlinePlanningIn) -> OutlinePageOut:
    """Set planning fields (owner, reviewer, budget, due, status) on many sections of the bid's latest outline in one call, all or
    nothing: 400 with what is wrong when a section or a value is not valid, and nothing changes. The outline is changed in place (no
    run, no new outline). Returns the page as `GET /outline` does. 404 when no outline has been made."""
    found = latest_outline(bid.paths)
    if found is None:
        raise NotFound("no outline has been made for this bid")
    try:
        record, _ = set_planning(found, body.parts, body.set)
    except OutlineError as e:
        raise BadRequest(str(e)) from e
    replace_outline(bid.paths, record)
    return _page(bid, ledger, svc)


@router.delete("/api/bids/{bid}/outline", status_code=204)
async def clear(bid: BidDep) -> Response:
    """Remove every stored outline of the bid (each record and the questions closed on it): the outline page then shows none, and an
    `[[outline:ID]]` card of an earlier chat message answers 404 for it. 204 also when there was nothing to clear."""
    clear_outlines(bid.paths)
    return Response(status_code=204)
