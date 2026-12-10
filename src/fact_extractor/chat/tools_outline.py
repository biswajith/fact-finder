"""The chat's outline tools: `outline` makes the outline of the response (as long as it takes, with progress lines) and stores it,
applying again the customer's instructions of the latest one; `get_outline` reads one that was stored, in summary or one part in
full; `answer_outline` applies the customer's answer to one of its open questions; `edit_outline` changes it in the customer's words
or withdraws one of their instructions (outline/run.py, outline/answer.py, outline/edit.py; DECISIONS 9.46, and 9.49 for
edit_outline). Every outline told carries the open conflicts its items are in, looked up when it is told (`outline.conflict_links`),
its questions closed by an answer that changed nothing, and the customer's instructions with whether each applies."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from ..domain.records import Rec, as_list, items, recs, strs, text
from ..domain.types import Json
from ..ledger import BadRequest, Ledger
from ..matrix import MatrixService
from ..outline import (Answer, Edited, OutlineError, answer_question, answers_of, check_answer, changed_since, check_edit, close_question,
                       closed_questions, conflict_links, counts_of, edit_outline, internal_fact_ids, latest_outline, make_outline,
                       open_questions, shown_instructions, shown_question, store_outline, stored_outline, stored_outlines,
                       Watch, withdraw_instruction)
from ..store.layout import BidPaths
from .ask import OutlineChoice
from .args import AnswerOutlineArgs, EditOutlineArgs, GetOutlineArgs, OutlineArgs
from .ctx import Ctx
from .errors import ToolError
from .inturn import InTurnLog

WHOLE_RESPONSE = "the whole response"
LEFT_AS_IT_IS = "Your answer leaves the outline as it is, so no new outline was stored."
NOTHING_CHANGED = "Nothing in the outline was changed, so no new outline was stored."
WITHDRAWN = "Instruction {id} is withdrawn: it will not be applied when the outline is made again."
STAYS = "What it changed stays in this outline until the outline is made again or you say how it should be instead."
UNBACKED = ("No tool refused it: the reason in why_not is the outline editor's own claim, not a rule of the tools, so do not tell the customer it "
            "cannot be done or that the buyer must be asked. The edit tools it did not try for this instruction: {tools}. Say plainly that nothing "
            "stopped it and offer the customer one of them (or edit_outline again, naming the part or parts by number and title).")
SHOWN = ("id", "words", "source", "state", "reason", "guidance")  # what the model is told of each instruction


def _watch(ctx: Ctx) -> Watch:
    """Who an outline run tells as it goes: the lines and the outline as it is built, streamed while the tool runs."""
    return Watch(progress=ctx.progress, build=ctx.build)


def _alone(name: str) -> str:
    return f"call {name} alone, in its own reply: it takes several minutes, so no other tool may be called in the same reply"


def conflicts_of(ledger: Ledger, record: Rec) -> list[Rec]:
    """The open conflicts of the bid that hold an item of the outline, as they are now: a settled one is gone at once."""
    return conflict_links(record, ledger.state().conflicts, internal_fact_ids(ledger))


def _summary(record: Rec, closed: Mapping[str, Rec], links: Sequence[Rec]) -> Rec:
    """What the tools tell the model of an outline: its parts in order, each with its number (its place in the list, 1 first, as the
    customer sees it on the card and the page; "section 13" is the part with number 13) and its key (what the tools take), with their counts, what was left out or is for sending, the
    open questions, the answers, the customer's instructions, the open conflicts that hold an item of it."""
    parts: list[Json] = [{"number": n, "key": text(p, "key"), "title": text(p, "title"), "kind": text(p, "kind"), "proposed": p.get("proposed") is True,
                          "returned_as": as_list(strs(p, "returned_as")), "items": len(items(p, "items")), "mentioned": len(items(p, "also")),
                          "criteria": len(items(p, "criteria"))} for n, p in enumerate(recs(record, "parts"), start=1)]
    counts = counts_of(record)
    return {"outline_id": text(record, "id"), "parts": parts, "left_out": counts["left_out"], "sending": counts["sending"],
            "not_placed": counts["not_placed"], "questions": as_list(shown_question(q) for q in open_questions(record, closed)), "answers": as_list(answers_of(record, closed)),
            "instructions": as_list({k: i[k] for k in SHOWN} for i in shown_instructions(record)), "conflicts": as_list(links),
            "faults": len(items(record, "faults")), "marker": f"[[outline:{text(record, 'id')}]]"}


def _told(ledger: Ledger, record: Rec) -> Rec:
    """The summary of a stored outline as it is now: its closed questions and its open conflicts read with it."""
    return _summary(record, closed_questions(ledger.bid.paths, text(record, "id")), conflicts_of(ledger, record))


async def outline_tool(ctx: Ctx, a: OutlineArgs) -> Rec:
    """Make the outline, store it, and tell the model its ID, its parts, what was left out, the open questions, the customer's
    instructions (those of the bid's latest outline, applied again, each with whether it was) and the marker. Refused (ToolError) when
    the bid's latest outline covers the same thing and is not stale, unless `new` is true: it is read, not made again."""
    if ctx.other_calls > 1:  # the calls of the round other than ask_customer, this one included
        raise ToolError(_alone("outline"))
    view = MatrixService(ctx.holder.model).view(ctx.ledger)
    model = InTurnLog(ctx.holder.model, ctx.tlog) if ctx.tlog else ctx.holder.model
    latest = latest_outline(ctx.ledger.bid.paths)
    about = a.about or WHOLE_RESPONSE
    if latest is not None and not a.new and text(latest, "about") == about and not changed_since(ctx.ledger, view, latest):
        raise ToolError(f"the bid already has an up-to-date outline of {about}: {text(latest, 'id')}, with {len(recs(latest, 'parts'))} parts. "
                        "Read it with get_outline and tell the customer what it holds. Call outline again only with new: true, when the customer "
                        "asked for a new outline in place of it (or get_outline says it is stale)")
    given = recs(latest, "instructions") if latest is not None else []
    try:
        record = await make_outline(model, ctx.ledger, view, about=about, watch=_watch(ctx), instructions=given)
    except OutlineError as e:
        raise ToolError(str(e)) from e
    return _told(ctx.ledger, store_outline(ctx.ledger.bid.paths, record))


def replaced_by(paths: BidPaths, record: Rec, *, then: str = "answer its question there") -> str:
    """Why the outline cannot be answered (or changed) because a later one exists: what to do instead (`then`, said of the later
    one); empty when it is the bid's latest."""
    latest = latest_outline(paths)
    if latest is None or text(latest, "id") == text(record, "id"):
        return ""
    return f"outline {text(record, 'id')} was replaced by {text(latest, 'id')}: {then}"


def clicked(paths: BidPaths, click: OutlineChoice) -> tuple[Rec, Rec]:
    """A click on a button of an outline's open question, checked: the question and the option picked. BadRequest, with what was
    wrong, when the outline is missing, is not the bid's latest or cannot be answered, or the question or option is not an open one."""
    found = stored_outline(paths, click.outline_id)
    if found is None:
        raise BadRequest(f"no outline {click.outline_id} for this bid")
    if why := replaced_by(paths, found):
        raise BadRequest(why)
    try:
        question = check_answer(found, finding=click.finding, option=click.option, words=None,
                                closed=closed_questions(paths, click.outline_id))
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


def _part(record: Rec, key: str, links: Sequence[Rec]) -> Rec:
    """One part in full: its fields, its plan, the customer's instructions it follows (`guidance`: their ID and words) and each item
    answered in full, mentioned or scored in it (`items`, `also`, `criteria` name which), each with the requirement it is the same as
    (a pass/fail condition's twin) and the open conflicts it is in."""
    part = next((p for p in recs(record, "parts") if text(p, "key") == key), None)
    if part is None:
        shown = [f"{n}. {text(p, 'key')} {text(p, 'title')}" for n, p in enumerate(recs(record, "parts"), start=1)]
        raise ToolError(f"no part {key} in outline {text(record, 'id')}; the parts are (number. key title): {'; '.join(shown)}")
    placed = set(strs(part, "items") + strs(part, "also") + strs(part, "criteria"))
    held: list[Json] = [{"label": text(i, "label"), "list": text(i, "list"), "text": text(i, "text"), "fact_ids": as_list(strs(i, "fact_ids")),
                         "same_as": text(i, "same_as"), "conflicts": [text(c, "conflict_id") for c in links if text(i, "label") in strs(c, "labels")]}
                        for i in recs(record, "items") if text(i, "label") in placed]
    words = {text(i, "id"): text(i, "words") for i in recs(record, "instructions")}
    guidance: list[Json] = [{"id": g, "words": words.get(g, "")} for g in strs(part, "guidance")]
    return {"outline_id": text(record, "id"), **{k: v for k, v in part.items() if k != "items"}, "items": held, "guidance": guidance}


async def get_outline_tool(ctx: Ctx, a: GetOutlineArgs) -> Rec:
    record = _stored(ctx.ledger.bid.paths, a.outline_id)
    if a.part is not None:
        return _part(record, a.part, conflicts_of(ctx.ledger, record))
    return {**_told(ctx.ledger, record), "stale": changed_since(ctx.ledger, MatrixService(ctx.holder.model).view(ctx.ledger), record)}


async def answer_outline_tool(ctx: Ctx, a: AnswerOutlineArgs) -> Rec:
    """Answer one open question of the bid's latest outline and tell the model what the outline says then (as outline does). An
    answer that changes the outline stores the new outline it makes; one that changes nothing stores none, closes the question and
    says so (changed false)."""
    if ctx.other_calls > 1:
        raise ToolError(_alone("answer_outline"))
    paths = ctx.ledger.bid.paths
    record = _stored(paths, a.outline_id)
    if why := replaced_by(paths, record):
        raise ToolError(why)
    view = MatrixService(ctx.holder.model).view(ctx.ledger)
    model = InTurnLog(ctx.holder.model, ctx.tlog) if ctx.tlog else ctx.holder.model
    try:
        got = await answer_question(model, ctx.ledger, view, record=record, answer=Answer(a.finding, a.option, a.words), watch=_watch(ctx),
                                    closed=closed_questions(paths, text(record, "id")))
    except OutlineError as e:
        raise ToolError(str(e)) from e
    answered: Json = {"question": text(got.answer, "question"), "answer": text(got.answer, "answer"), "did": as_list(strs(got.answer, "did"))}
    if got.record is None:
        close_question(paths, text(record, "id"), got.answer)
        return {**_told(ctx.ledger, record), "answered": answered, "changed": False, "said": LEFT_AS_IT_IS}
    return {**_told(ctx.ledger, store_outline(paths, got.record)), "answered": answered}


async def edit_outline_tool(ctx: Ctx, a: EditOutlineArgs) -> Rec:
    """Change the bid's latest outline in the customer's words, or withdraw one of their instructions, and tell the model what the
    outline says then (as outline does) with what was done (`edited`). A change stores the new outline it makes; one that changes
    nothing stores none and says so (changed false); a withdrawal always stores one."""
    if ctx.other_calls > 1:
        raise ToolError(_alone("edit_outline"))
    paths = ctx.ledger.bid.paths
    record = _stored(paths, a.outline_id)
    if why := replaced_by(paths, record, then="change that one"):
        raise ToolError(why)
    try:
        check_edit(record, words=a.words, withdraw=a.withdraw)
        got = await _edited(ctx, record, a)
    except OutlineError as e:
        raise ToolError(str(e)) from e
    ctx.outline_edits.append(got.edited)
    unbacked = [UNBACKED.format(tools=", ".join(strs(got.edited, "untried")) or "none")] if got.edited.get("unbacked") is True else []
    if got.record is None:
        return {**_told(ctx.ledger, record), "edited": got.edited, "changed": False, "said": " ".join([NOTHING_CHANGED, *unbacked])}
    told = {**_told(ctx.ledger, store_outline(paths, got.record)), "edited": got.edited}
    if a.withdraw is None:
        return {**told, "said": " ".join(unbacked)} if unbacked else told
    return {**told, "said": " ".join([WITHDRAWN.format(id=a.withdraw), *([STAYS] if strs(got.edited, "stays") else [])])}


async def _edited(ctx: Ctx, record: Rec, a: EditOutlineArgs) -> Edited:
    """The outline package's change in words (`edit_outline`) or withdrawal (`withdraw_instruction`), with the model logged."""
    view = MatrixService(ctx.holder.model).view(ctx.ledger)
    model = InTurnLog(ctx.holder.model, ctx.tlog) if ctx.tlog else ctx.holder.model
    closed = closed_questions(ctx.ledger.bid.paths, text(record, "id"))
    if a.withdraw is not None:
        return await withdraw_instruction(model, ctx.ledger, view, record=record, instruction=a.withdraw, watch=_watch(ctx), closed=closed)
    return await edit_outline(model, ctx.ledger, view, record=record, words=str(a.words), watch=_watch(ctx), closed=closed)
