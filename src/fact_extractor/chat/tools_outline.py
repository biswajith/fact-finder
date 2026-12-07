"""The chat's outline tools: `outline` makes the outline of the response (as long as it takes, with progress lines) and stores it;
`get_outline` reads one that was stored, in summary or one part in full (outline/run.py, DECISIONS 9.46)."""

from __future__ import annotations

from ..domain.records import Rec, as_list, items, number, recs, strs, sub, text
from ..domain.types import Json
from ..ledger import BadRequest
from ..matrix import MatrixService
from ..outline import (Answer, OutlineError, answer_question, answerable, check_answer, fingerprint, gather, latest_outline, make_outline, store_outline,
                       stored_outline, stored_outlines)
from ..store.layout import BidPaths
from .ask import OutlineChoice
from .args import AnswerOutlineArgs, GetOutlineArgs, OutlineArgs
from .ctx import Ctx
from .errors import ToolError
from .inturn import InTurnLog

WHOLE_RESPONSE = "the whole response"


def _alone(name: str) -> str:
    return f"call {name} alone, in its own reply: it takes several minutes, so no other tool may be called in the same reply"


def _summary(record: Rec) -> Rec:
    """What both tools tell the model of an outline: its parts in order with their counts, what was left out or is for sending, the open questions."""
    totals = [sub(sub(record, "totals"), k) for k in sub(record, "totals")]
    parts: list[Json] = [{"key": text(p, "key"), "title": text(p, "title"), "kind": text(p, "kind"), "proposed": p.get("proposed") is True,
                          "returned_as": as_list(strs(p, "returned_as")), "items": len(items(p, "items"))} for p in recs(record, "parts")]
    questions: list[Json] = [{"finding": text(q, "finding"), "question": text(q, "question"),
                              "options": [{"key": text(o, "key"), "label": text(o, "label")} for o in recs(q, "options")]}
                             for q in recs(record, "questions")]
    return {"outline_id": text(record, "id"), "parts": parts, "left_out": sum(number(t, "left_out") for t in totals),
            "sending": sum(number(t, "sending") for t in totals), "not_placed": sum(number(t, "not_placed") for t in totals),
            "questions": questions, "faults": len(items(record, "faults")), "marker": f"[[outline:{text(record, 'id')}]]"}


async def outline_tool(ctx: Ctx, a: OutlineArgs) -> Rec:
    """Make the outline, store it, and tell the model its ID, its parts, what was left out, the open questions and the marker."""
    if ctx.other_calls > 1:  # the calls of the round other than ask_customer, this one included
        raise ToolError(_alone("outline"))
    view = MatrixService(ctx.summaries.model).view(ctx.ledger)
    model = InTurnLog(ctx.summaries.model, ctx.tlog) if ctx.tlog else ctx.summaries.model
    try:
        record = await make_outline(model, ctx.ledger, view, about=a.about or WHOLE_RESPONSE, progress=ctx.progress)
    except OutlineError as e:
        raise ToolError(str(e)) from e
    return _summary(store_outline(ctx.ledger.bid.paths, record))


def replaced_by(paths: BidPaths, record: Rec) -> str:
    """Why the outline cannot be answered because a later one exists: what to do instead; empty when it is the bid's latest."""
    latest = latest_outline(paths)
    if latest is None or text(latest, "id") == text(record, "id"):
        return ""
    return f"outline {text(record, 'id')} was replaced by {text(latest, 'id')}: answer its question there"


def clicked(paths: BidPaths, click: OutlineChoice) -> tuple[Rec, Rec]:
    """A click on a button of an outline's open question, checked: the question and the option picked. BadRequest, with what was
    wrong, when the outline is missing, is not the bid's latest or cannot be answered, or the question or option is not an open one."""
    found = stored_outline(paths, click.outline_id)
    if found is None:
        raise BadRequest(f"no outline {click.outline_id} for this bid")
    if why := replaced_by(paths, found) or answerable(found):
        raise BadRequest(why)
    try:
        question = check_answer(found, finding=click.finding, option=click.option, words=None)
    except OutlineError as e:
        raise BadRequest(str(e)) from e
    return question, next(o for o in recs(question, "options") if text(o, "key") == click.option)


def _stored(paths: BidPaths, outline_id: str | None) -> Rec:
    """The outline asked for, or the latest; a ToolError that says what the bid has otherwise."""
    if outline_id is None:
        found = latest_outline(paths)
        if found is None:
            raise ToolError("no outline has been made for this bid: call outline to make one")
        return found
    found = stored_outline(paths, outline_id)
    if found is None:
        ids = sorted(stored_outlines(paths))
        raise ToolError(f"no outline {outline_id} for this bid; " + (f"the stored outlines are: {', '.join(ids)}" if ids else
                                                                     "none is stored: call outline to make one"))
    return found


def _stale(ctx: Ctx, record: Rec) -> bool:
    """Whether the bid's items, their places or its parts have changed since the outline was made."""
    view = MatrixService(ctx.summaries.model).view(ctx.ledger)
    return fingerprint(gather(ctx.ledger.bid, ctx.ledger, view), view) != text(record, "built_from")


def _part(record: Rec, key: str) -> Rec:
    """One part in full: its fields, its plan and each item placed in it."""
    part = next((p for p in recs(record, "parts") if text(p, "key") == key), None)
    if part is None:
        keys = [text(p, "key") for p in recs(record, "parts")]
        raise ToolError(f"no part {key} in outline {text(record, 'id')}; the parts are: {', '.join(keys)}")
    placed = set(strs(part, "items"))
    held: list[Json] = [{"label": text(i, "label"), "list": text(i, "list"), "text": text(i, "text"), "fact_ids": as_list(strs(i, "fact_ids"))}
                        for i in recs(record, "items") if text(i, "label") in placed]
    return {"outline_id": text(record, "id"), **{k: v for k, v in part.items() if k != "items"}, "items": held}


async def get_outline_tool(ctx: Ctx, a: GetOutlineArgs) -> Rec:
    record = _stored(ctx.ledger.bid.paths, a.outline_id)
    if a.part is not None:
        return _part(record, a.part)
    return {**_summary(record), "stale": _stale(ctx, record)}


async def answer_outline_tool(ctx: Ctx, a: AnswerOutlineArgs) -> Rec:
    """Answer one open question of the bid's latest outline, store the new outline it makes, and tell the model what it says (as outline does)."""
    if ctx.other_calls > 1:
        raise ToolError(_alone("answer_outline"))
    paths = ctx.ledger.bid.paths
    record = _stored(paths, a.outline_id)
    if why := replaced_by(paths, record):
        raise ToolError(why)
    view = MatrixService(ctx.summaries.model).view(ctx.ledger)
    model = InTurnLog(ctx.summaries.model, ctx.tlog) if ctx.tlog else ctx.summaries.model
    try:
        made = await answer_question(model, ctx.ledger, view, record=record, answer=Answer(a.finding, a.option, a.words), progress=ctx.progress)
    except OutlineError as e:
        raise ToolError(str(e)) from e
    stored = store_outline(paths, made)
    done = recs(stored, "answers")[-1]
    return {**_summary(stored), "answered": {"question": text(done, "question"), "answer": text(done, "answer"), "did": as_list(strs(done, "did"))}}
